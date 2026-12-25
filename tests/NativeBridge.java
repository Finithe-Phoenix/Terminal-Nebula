package dev.nebula.terminal;

import java.nio.file.*;
import java.util.UUID;

public class NativeBridge {
    private native String probe(String dir, String token);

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
            if (descriptors() != before) throw new AssertionError("descriptor leak");
            if (ProcessHandle.current().children().findAny().isPresent()) throw new AssertionError("child leak");
            System.out.println("JNI: 20/20 PTYs, stable fd count and no remaining child");
        } finally {
            Files.delete(dir);
        }
    }
}
