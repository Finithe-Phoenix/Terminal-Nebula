package dev.nebula.terminal;

import java.nio.file.*;
import java.util.UUID;

public class NativeBridge {
    private native String probe(String dir, String token);

    private native void open(String dir, int rows, int cols);
    private native byte[] step(byte[] keys, int rows, int cols, int scroll, int wake);
    private native void close();

    private int expect(String keys, String expected) {
        long deadline = System.nanoTime() + 5_000_000_000L;
        String last = "";
        while (System.nanoTime() < deadline) {
            byte[] frame = step(keys.getBytes(java.nio.charset.StandardCharsets.UTF_8), 32, 110, 0, -1);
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
        open(dir.toString(), 24, 80);
        try {
            expect("", "nebula $");
            expect("mkdir demo && cd demo && export MSG=café && pwd\r", "/demo");
            expect("echo $MSG | grep caf > result; cat result\r", "café");
            if (!Files.readString(dir.resolve("demo/result")).strip().equals("café"))
                throw new AssertionError("File content mismatch");
            expect("stty size\r","32 110");
            expect("echo READY-$$; sleep 30\r", "READY-" + ProcessHandle.current().children().findFirst().orElseThrow().pid());
            Thread.sleep(100);
            expect("\003", "^C");
            expect("echo resumed-$MSG\r","resumed-café");
            if (expect("exit 19\r",null) != 19) throw new AssertionError("exit status");
        } finally {
            close();
            Files.deleteIfExists(dir.resolve("demo/result"));
            Files.deleteIfExists(dir.resolve("demo"));
        }
    }

    private static long descriptors() throws Exception {
        try (var files = Files.list(Path.of("/proc/self/fd"))) {
            return files.count();
        }
    }

    public static void main(String[] args) throws Exception {
        System.loadLibrary("neb_core");
        NativeBridge bridge = new NativeBridge();
        Path dir = Files.createTempDirectory("nebula test ");
        try {
            String token = UUID.randomUUID().toString().replace("-", "");
            String error = bridge.probe(dir.resolve("missing").toString(), token);
            if (!error.startsWith("Error")) throw new AssertionError(error);
            long before = descriptors();
            for (int cycle = 0; cycle < 20; cycle++) {
                String marker = UUID.randomUUID().toString().replace("-", "");
                String result = bridge.probe(dir.toString(), marker);
                if (!result.matches("OK /dev/pts/[0-9]+ · exit 17")) throw new AssertionError(result);
            }
            bridge.interactive(dir);
            if (descriptors() != before) throw new AssertionError("descriptor leak");
            if (ProcessHandle.current().children().findAny().isPresent()) throw new AssertionError("child leak");
            System.out.println("JNI: 20/20 PTYs, stable fd count and no remaining child");
        } finally {
            Files.delete(dir);
        }
    }
}
