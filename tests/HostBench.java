package dev.nebula.terminal;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;

// A Linux-only JNI baseline, without Android UI or Android command tracking.
public final class HostBench {
    private final NativeBridge bridge = new NativeBridge();
    private static final int ROWS = 48, COLS = 140;
    private static final byte[] EMPTY = new byte[0];
    private int offset;
    private long bytes;
    private int frames;

    private String decode(byte[] frame) {
        frames++;
        bytes += frame.length;
        var data = ByteBuffer.wrap(frame);
        if (data.getInt() != -1) throw new AssertionError("Shell terminated");
        data.position(8);
        int high = (data.get() & 16) << 12;
        offset = high + Short.toUnsignedInt(data.getShort());
        var out = new StringBuilder();
        while (data.hasRemaining()) {
            int row = Short.toUnsignedInt(data.getShort());
            data.position(data.position()+13);
            int length = Short.toUnsignedInt(data.getShort());
            out.append(row).append(':').append(new String(frame, data.position(), length, StandardCharsets.UTF_8)).append('\n');
            data.position(data.position()+length);
        }
        return out.toString();
    }

    private String expect(String keys, String expected) {
        byte[] pending = keys.getBytes(StandardCharsets.UTF_8);
        long until = System.nanoTime() + TimeUnit.SECONDS.toNanos(15);
        while (System.nanoTime() < until) {
            var data = bridge.step(pending, ROWS, COLS, 0, -1);
            pending = EMPTY;
            if (data == null) continue;
            String screen = decode(data);
            if (screen.contains(expected)) return screen;
        }
        throw new AssertionError("Missing " + expected);
    }

    private void start(String dir) {
        bridge.open(dir, "", dir, ROWS, COLS, 0);
        expect("", "nebula $ ");
    }

    private static void report(String name, long[] ns) {
        long[] sorted = ns.clone();
        Arrays.sort(sorted);
        System.out.printf(Locale.ROOT, "%s n=%d median_ms=%.4f p95_ms=%.4f%n", name, ns.length,
            (sorted[(ns.length-1)/2] + sorted[ns.length/2])/2e6,
            sorted[(int)Math.ceil(ns.length*0.95)-1]/1e6);
        System.out.println(name + "_ns=" + Arrays.toString(ns));
    }

    private static long pssKiB() throws java.io.IOException {
        String entry = Files.readAllLines(Path.of("/proc/self/smaps_rollup")).stream()
            .filter(row -> row.startsWith("Pss:")).findFirst().orElseThrow();
        return Long.parseLong(entry.split("\\s+")[1]);
    }

    // Separate JVM per sample. Take both readings before decoding the search
    // frame in Java so the first search can be compared across Rust builds.
    private void searchMemory(String dir) throws java.io.IOException {
        try {
            start(dir);
            expect("k=synthetic; echo start-$k; seq 1 100000; echo end-$k\r",
                "45:100000\n46:end-synthetic\n47:nebula $ ");
            pssKiB();
            var before = pssKiB();
            long start = System.nanoTime();
            var frame = bridge.search("start-synthetic", true);
            long elapsed = System.nanoTime() - start;
            long after = pssKiB();
            if (frame == null || !decode(frame).startsWith("0:start-synthetic\n1:1\n2:2\n") || offset < 99000)
                throw new AssertionError("First search failed");
            if (bridge.search("does-not-exist", false) != null)
                throw new AssertionError("Unexpected match");
            var next = bridge.step(EMPTY, ROWS, COLS, -1, -1);
            if (next == null || !decode(next).startsWith("0:1\n1:2\n"))
                throw new AssertionError("Miss changed viewport");
            System.out.printf("before_kib=%d after_kib=%d delta_kib=%d search_ns=%d%n",
                before, after, after - before, elapsed);
        } finally { bridge.close(); }
    }

    private static void simultaneous(String dir) throws Exception {
        final int count = 20;
        var pool = Executors.newFixedThreadPool(count);
        var reclaimed = new java.util.concurrent.atomic.AtomicLong();
        long[] trimNs = new long[count];
        var stage = new java.util.concurrent.atomic.AtomicInteger();
        var barrier = new CyclicBarrier(count, () -> {
            if (ProcessHandle.current().children().count() != count) throw new AssertionError("Expected 20 PTYs");
            try {
                long pss = pssKiB();
                System.out.println(List.of("twenty_idle", "twenty_loaded", "twenty_searched",
                    "twenty_paged", "twenty_compacted").get(stage.getAndIncrement()) +
                    "_jvm_pss_kib=" + pss);
            } catch (java.io.IOException unavailable) {
                System.out.println("Linux PSS unavailable");
            }
        });
        try {
            var tasks = new ArrayList<Future<Void>>();
            for (int i = 0; i < count; i++) {
                final int tab = i;
                tasks.add(pool.submit(() -> {
                    var shell = new HostBench();
                    try {
                        shell.start(dir);
                        shell.expect("TAB=" + tab + "; echo ready-$TAB-ok\r","ready-"+tab+"-ok");
                        barrier.await(15, TimeUnit.SECONDS);
                        String last = "45:20000\n46:done-" + tab + "-ok\n47:nebula $ ";
                        shell.expect("seq 1 20000; echo done-$TAB-ok\r", last);
                        var screen = shell.bridge.step(EMPTY, ROWS, COLS, 1000, -1);
                        if (screen == null || !shell.decode(screen).startsWith("0:18955\n") || shell.offset != 1000)
                            throw new AssertionError("Scrollback mismatch in tab " + tab);
                        barrier.await(30, TimeUnit.SECONDS);
                        if (shell.bridge.search("unknown-absent", true) != null)
                            throw new AssertionError("False match in tab " + tab);
                        var match = shell.bridge.search("ready-" + tab + "-ok", true);
                        if (match == null || !shell.decode(match).startsWith("0:ready-" + tab + "-ok\n")
                                || shell.offset < 19000)
                            throw new AssertionError("Missing independent match in tab " + tab);
                        barrier.await(30, TimeUnit.SECONDS);
                        // Revisit the styled tail and expand 40 different windows.
                        for (int page = 1; page <= 40; page++) {
                            var next = shell.bridge.step(EMPTY, ROWS, COLS,
                                    page == 1 ? ROWS - shell.offset : ROWS, -1);
                            if (next == null || shell.decode(next).isEmpty() || shell.offset != page * ROWS)
                                throw new AssertionError("Paging mismatch in tab " + tab);
                        }
                        if (!Arrays.equals(match, shell.bridge.search("ready-" + tab + "-ok", true)))
                            throw new AssertionError("Archive changed after paging");
                        barrier.await(30, TimeUnit.SECONDS);
                        long start = System.nanoTime();
                        long released = shell.bridge.compact();
                        trimNs[tab] = System.nanoTime() - start;
                        if (released < 1000000 || shell.bridge.compact() != 0)
                            throw new AssertionError("Compaction mismatch in tab " + tab);
                        reclaimed.addAndGet(released);
                        barrier.await(30, TimeUnit.SECONDS);
                        if (!Arrays.equals(match, shell.bridge.search("ready-" + tab + "-ok", true)))
                            throw new AssertionError("Archive changed after compaction");
                        shell.expect("echo resumed-$TAB-ok\r","resumed-"+tab+"-ok");
                        if (shell.offset != 0) throw new AssertionError("Did not return to live output");
                    } finally {
                        shell.bridge.close();
                    }
                    return null;
                }));
            }
            for (var task : tasks) task.get(60, TimeUnit.SECONDS);
        } finally {
            pool.shutdownNow();
            pool.awaitTermination(20, TimeUnit.SECONDS);
        }
        if (ProcessHandle.current().children().findAny().isPresent()) throw new AssertionError("Remaining children");
        report("compact", trimNs);
        System.out.println("trimmed_capacity_bytes=" + reclaimed.get());
        System.out.println("concurrent_shells=20 independent_variables=20 lines_each=20000 scrolled_rows_each=1000 independent_searches=20 remaining_children=0");
    }

    private void benchmark(String dir) {
        long[] launch = new long[30], echo = new long[40], burst = new long[30];
        for (int i = -5; i < launch.length; i++) {
            try {
                long t = System.nanoTime();
                start(dir);
                if (i >= 0) launch[i] = System.nanoTime() - t;
            } finally { bridge.close(); }
        }
        report("open_to_prompt", launch);
        try {
            start(dir);
            expect("seq 1 80\r", ":80\n47:nebula $ ");
            String line = "nebula $ ";
            for (int i = -5; i < echo.length; i++) {
                line += "x";
                long t = System.nanoTime();
                expect("x", line);
                if (i >= 0) echo[i] = System.nanoTime() - t;
            }
            report("key_to_decoded_echo", echo);
            expect("\025echo ready-$$\r", "46:ready-");
            // The command line itself cannot match the marker expanded by the shell.
            for (int i = -2; i < burst.length; i++) {
                String end = "46:ok-" + i + "-done\n47:nebula $ ";
                long t = System.nanoTime();
                String result = expect("n=" + i + "; seq 1 100000; echo ok-$n-done\r", end);
                if (i >= 0) burst[i] = System.nanoTime() - t;
                if (!result.contains("45:100000\n46:ok-")) throw new AssertionError("Missing last line");
            }
            report("seq_100000_to_prompt", burst);
            // 46 visible numbers, then the completion marker and the prompt.
            var history = bridge.step(EMPTY, ROWS, COLS, 100000, -1);
            if (history == null) throw new AssertionError("Missing scrollback frame");
            String top = decode(history);
            if (offset != 100000 || !top.contains("46:1\n47:2\n")) throw new AssertionError("Bad scroll offset "+offset);
            System.out.printf("retained_scrollback=%d first_row=%s frames_including_warmup=%d frame_bytes_including_warmup=%d%n", offset, top.lines().findFirst().orElseThrow(), frames, bytes);
            long[] search = new long[30];
            for (int i = 0; i < search.length; i++) {
                long t = System.nanoTime();
                String row = decode(bridge.search("ok-28-done", true));
                search[i] = System.nanoTime() - t;
                if (!row.startsWith("0:ok-28-done\n") || offset < 99000) throw new AssertionError("Search failed "+offset);
            }
            report("search_100000_to_decoded", search);
        } finally { bridge.close(); }
    }

    public static void main(String[] args) throws Exception {
        System.loadLibrary("neb_core");
        System.out.printf("JVM=%s OS=%s arch=%s grid=%dx%d%n", System.getProperty("java.version"),
            System.getProperty("os.name"), System.getProperty("os.arch"), ROWS, COLS);
        Path temp = Files.createTempDirectory("nebula-perf");
        try {
            if (Arrays.equals(args, new String[]{"--search-memory"})) {
                new HostBench().searchMemory(temp.toString());
                return;
            }
            new HostBench().benchmark(temp.toString());
            simultaneous(temp.toString());
        } finally { Files.delete(temp); }
    }
}
