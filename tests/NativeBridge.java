package dev.nebula.terminal;

import java.nio.file.*;
import java.util.UUID;

public class NativeBridge {
    private native String probe(String dir, String token);

    native void open(String dir, String libraries, String cwd, int rows, int cols, int mode);
    private void open(String dir, String libraries, String cwd, int rows, int cols) {
        open(dir, libraries, cwd, rows, cols, 0);
    }
    private native String directory();
    native long compact();
    native int inputRoom();
    native byte[] search(String query, boolean older);
    native byte[] step(byte[] keys, int rows, int cols, int scroll, int wake);
    native void close();

    private int expect(String keys, String expected) {
        return expect(keys, expected, 32, 110);
    }

    private int expect(String keys, String expected, int rows, int columns) {
        long deadline = System.nanoTime() + 5_000_000_000L;
        String last = "";
        while (System.nanoTime() < deadline) {
            byte[] frame = step(keys.getBytes(java.nio.charset.StandardCharsets.UTF_8), rows, columns, 0, -1);
            keys = "";
            if (frame == null) continue;
            var buf = java.nio.ByteBuffer.wrap(frame);
            int code = buf.getInt();
            buf.position(11);
            var screen = new StringBuilder();
            while (buf.hasRemaining()) {
                buf.position(buf.position() + 15);
                byte[] text = new byte[Short.toUnsignedInt(buf.getShort())];
                buf.get(text);
                screen.append(new String(text, java.nio.charset.StandardCharsets.UTF_8));
            }
            last = screen.toString();
            if (expected == null ? code != -1 : last.contains(expected)) return code;
        }
        throw new AssertionError("Missing " + expected + " in " + last);
    }

    private void interactive(Path dir) throws Exception {
        open(dir.toString(), "", dir.toString(), 24, 80);
        try {
            expect("", "nebula $");
            expect("mkdir demo && cd demo && export MSG=café && pwd\r", "/demo");
            expect("echo $MSG | grep caf > result; echo saved-$(cat result)\r", "saved-café");
            if (!dir.resolve("demo").toString().equals(directory()))
                throw new AssertionError("PTY cwd mismatch: " + directory());
            if (!Files.readString(dir.resolve("demo/result")).strip().equals("café"))
                throw new AssertionError("File content mismatch");
            expect("stty size\r","32 110");
            expect("echo READY-$$; sleep 30\r", "READY-" + ProcessHandle.current().children().findFirst().orElseThrow().pid());
            Thread.sleep(100);
            expect("\003", "^C");
            expect("echo resumed-$MSG\r","resumed-café");
            if (expect("exit 19\r",null) != 19) throw new AssertionError("exit status");
            close();
            open(dir.toString(), "", dir.resolve("demo").toString(), 24, 80);
            expect("cat result\r", "café");
            close();
            open(dir.toString(), "", dir.resolve("../").toString(), 24, 80);
            expect("", "nebula $");
            if (!dir.toString().equals(directory())) throw new AssertionError("unsafe cwd restored");
        } finally {
            close();
            Files.deleteIfExists(dir.resolve("demo/result"));
            Files.deleteIfExists(dir.resolve("demo"));
        }
    }

    private void inputPressure(Path dir) throws Exception {
        Path script = dir.resolve("reader.py");
        Path gate = dir.resolve("resume");
        Path result = dir.resolve("received");
        Files.writeString(script, """
            import pathlib, sys, time, tty, termios
            saved = termios.tcgetattr(0)
            try:
                tty.setraw(0)
                print("PAUSED", flush=True)
                deadline = time.monotonic() + 15
                while not pathlib.Path('resume').exists():
                    if time.monotonic() > deadline: raise TimeoutError
                    time.sleep(.01)
                data = sys.stdin.buffer.read(256000)
                pathlib.Path('received').write_bytes(data)
            finally:
                termios.tcsetattr(0, termios.TCSANOW, saved)
            print("DRAINED")
            """);
        open(dir.toString(), "", dir.toString(), 32, 110);
        try {
            expect("", "nebula $");
            final int limit = 128 * 1024;
            if (inputRoom() != limit) throw new AssertionError("fresh capacity");
            try {
                step(new byte[limit + 1], 32, 110, 0, -1);
                throw new AssertionError("oversized JNI array accepted");
            } catch (Exception e) {
                if (!(e instanceof java.io.IOException) || inputRoom() != limit) throw e;
            }
            expect("python3 reader.py\r", "PAUSED");
            byte[] data = new byte[256000];
            for (int i = 0; i < data.length; i++) data[i] = (byte) ('A' + i % 23);
            long deadline = System.nanoTime() + 10_000_000_000L;
            int pausedAt = 0;
            for (int offset = 0; offset < data.length; offset += 32000) {
                while (inputRoom() < 32000) {
                    if (System.nanoTime() > deadline) throw new AssertionError("pending input");
                    if (pausedAt == 0) {
                        pausedAt = offset;
                        Files.createFile(gate);
                    }
                    step(new byte[0], 32, 110, 0, -1);
                }
                step(java.util.Arrays.copyOfRange(data, offset, offset+32000), 32, 110, 0, -1);
            }
            expect("", "DRAINED");
            if (pausedAt == 0 || inputRoom() != limit || !java.util.Arrays.equals(data, Files.readAllBytes(result)))
                throw new AssertionError("lost, duplicated or reordered bytes");
            expect("echo recovered-$((7*6))\r", "recovered-42");
            System.out.println("JNI queue OK: 256000 bytes, paused at " + pausedAt +
                ", order and content exact, shell responsive, oversized array rejected");
        } finally {
            close();
            Files.deleteIfExists(script);
            Files.deleteIfExists(gate);
            Files.deleteIfExists(result);
        }
    }

    private void editor(Path dir) throws Exception {
        Path note = dir.resolve("note.txt");
        Files.writeString(note, "NEBULA_INITIAL\n");
        open(dir.toString(), "", dir.toString(), 32, 110);
        try {
            expect("", "nebula $");
            expect("vi -Nu NONE -n -i NONE note.txt\r", "NEBULA_INITIAL");
            expect("GoNEBULA_EDIT\u001b", "NEBULA_EDIT");
            expect("", "NEBULA_EDIT", 18, 54);
            expect(":wq\r", "nebula $", 18, 54);
            if (!Files.readString(note).equals("NEBULA_INITIAL\nNEBULA_EDIT\n"))
                throw new AssertionError("editor lost changes");
            if (expect("exit 0\r", null, 18, 54) != 0) throw new AssertionError("shell exit");
        } finally {
            close();
            Files.deleteIfExists(note);
        }
    }

    private static void concurrentTabs(Path dir) throws Exception {
        var start = new java.util.concurrent.CyclicBarrier(2);
        var pool = java.util.concurrent.Executors.newFixedThreadPool(2);
        try {
            var results = new java.util.ArrayList<java.util.concurrent.Future<Void>>();
            for (String name : new String[]{"first", "second"}) {
                results.add(pool.submit(() -> {
                    NativeBridge tab = new NativeBridge();
                    tab.open(dir.toString(), "", dir.toString(), 24, 80);
                    try {
                        tab.expect("", "nebula $");
                        tab.expect("export TAB=" + name + "; echo start-$TAB\r", "start-" + name);
                        start.await(5, java.util.concurrent.TimeUnit.SECONDS);
                        tab.expect("echo still-$TAB\r", "still-" + name);
                        if (tab.expect("\004", null) != 0) throw new AssertionError("Ctrl+D");
                    } finally {
                        tab.close();
                    }
                    return null;
                }));
            }
            for (var result : results) result.get(15, java.util.concurrent.TimeUnit.SECONDS);
        } finally {
            pool.shutdownNow();
        }
    }

    // Exercise bursts of simultaneous output in six tabs using the same native methods.
    private static void burst(Path dir) throws Exception {
        var pool = java.util.concurrent.Executors.newFixedThreadPool(6);
        try {
            for (int round = 0; round < 10; round++) {
                var ready = new java.util.concurrent.CyclicBarrier(6);
                var tasks = new java.util.ArrayList<java.util.concurrent.Future<Void>>();
                for (int i = 0; i < 6; i++) {
                    final int id = i;
                    tasks.add(pool.submit(() -> {
                        var tab = new NativeBridge();
                        tab.open(dir.toString(), "", dir.toString(), 32, 110);
                        try {
                            ready.await(10, java.util.concurrent.TimeUnit.SECONDS);
                            String cmd = "export TAB=" + id + "; seq 1 20000; echo DONE-$TAB; exit " + (10 + id) + "\r";
                            int code = tab.expect(cmd, "20000DONE-" + id);
                            if (code == -1) code = tab.expect("", null);
                            if (code != 10 + id) throw new AssertionError("wrong tab or exit status: " + code);
                        } finally {
                            tab.close();
                        }
                        return null;
                    }));
                }
                for (var task : tasks) task.get(30, java.util.concurrent.TimeUnit.SECONDS);
                if (ProcessHandle.current().children().findAny().isPresent())
                    throw new AssertionError("child leak in round " + round);
            }
        } finally {
            pool.shutdownNow();
        }
    }

    private static long descriptors() throws Exception {
        try (var files = Files.list(Path.of("/proc/self/fd"))) {
            return files.count();
        }
    }

    private static long terminalDescriptors() throws Exception {
        long count = 0;
        try (var entries = Files.newDirectoryStream(Path.of("/proc/self/fd"))) {
            for (Path entry : entries) {
                String target = Files.readSymbolicLink(entry).toString();
                if (target.startsWith("/dev/pts/") || target.equals("/dev/ptmx")) count++;
            }
        }
        return count;
    }

    public static void main(String[] args) throws Exception {
        System.loadLibrary("neb_core");
        NativeBridge bridge = new NativeBridge();
        Path dir = Files.createTempDirectory("nebula test ");
        try {
            String token = UUID.randomUUID().toString().replace("-", "");
            String error = bridge.probe(dir.resolve("missing").toString(), token);
            if (!error.startsWith("Error")) throw new AssertionError(error);
            long initialPtys = terminalDescriptors();
            long before = descriptors();
            for (int cycle = 0; cycle < 20; cycle++) {
                String marker = UUID.randomUUID().toString().replace("-", "");
                String result = bridge.probe(dir.toString(), marker);
                if (!result.matches("OK /dev/pts/[0-9]+ · exit 17")) throw new AssertionError(result);
            }
            if (descriptors() != before) throw new AssertionError("probe descriptor leak");
            // Initialize the JVM file and ProcessHandle APIs before measuring
            // repeated interactive cycles. Check PTY descriptors from the first one.
            bridge.interactive(dir);
            long baseline = descriptors();
            for (int cycle = 0; cycle < 3; cycle++) bridge.interactive(dir);
            long after = descriptors();
            if (after != baseline) throw new AssertionError("fd count " + baseline + " -> " + after);
            bridge.inputPressure(dir);
            bridge.editor(dir);
            concurrentTabs(dir);
            burst(dir);
            if (terminalDescriptors() != initialPtys) throw new AssertionError("PTY descriptor leak");
            if (ProcessHandle.current().children().findAny().isPresent()) throw new AssertionError("child leak");
            System.out.println("JNI: Vim resize and save, 20 probe cycles, 4 interactive cycles, 10 rounds of 6 tabs with 20k lines each, stable fd count, no remaining child");
        } finally {
            Files.delete(dir);
        }
    }
}
