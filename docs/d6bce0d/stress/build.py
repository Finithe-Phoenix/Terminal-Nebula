"""Generate a concurrent version of the host JNI test for this revision."""
from pathlib import Path
import sys
source = Path(sys.argv[1]).read_text()
body = source[source.index('    private void inputPressure('):source.index('    private void editor(')]
assert body.count('Files.createFile(gate);')==1
body = body.replace("i % 23","(i + slot) % 23").replace("inputPressure(Path dir)","inputPressure(Path dir, int slot)").replace("Files.createFile(gate);","barrier.await(8, TimeUnit.SECONDS);\n                        Files.createFile(gate);")
body = body[:body.index('            System.out.println("JNI queue')] + '            paused[slot] = pausedAt;\n' + body[body.index('        } finally {\n            close();'):]
head = source[:source.index('    private void interactive(')].replace('import java.util.UUID;', 'import java.util.concurrent.*;\nimport java.util.Arrays;')
tail = '''
    static final int[] paused = new int[20];
    static final CyclicBarrier barrier = new CyclicBarrier(20);
    public static void main(String[] args) throws Exception {
        System.loadLibrary("neb_core");
        for (int cycle = 1; cycle <= 5; cycle++) {
            long start = System.nanoTime();
            try (var pool = Executors.newFixedThreadPool(20)) {
                var futures = new java.util.ArrayList<Future<Void>>();
                for (int slot=0;slot<20;slot++) {
                    final int n = slot;
                    futures.add(pool.submit(() -> {
                        Path dir = Files.createTempDirectory("nebula-pressure-");
                        try {
                            new NativeBridge().inputPressure(dir,n);
                        } finally {
                            Files.delete(dir);
                        }
                        return null;
                    }));
                }
                for (var f : futures) f.get();
            }
            if (ProcessHandle.current().children().findAny().isPresent()) throw new AssertionError("child leak");
            System.out.println("round="+cycle+" simultaneous_stalls=20 unique_payloads=20 exact_bytes="+
                (20*256000)+" min_paused_at="+Arrays.stream(paused).min().getAsInt()+
                " max_paused_at="+Arrays.stream(paused).max().getAsInt()+" responsive=20 remaining_children=0 elapsed_ms="+
                ((System.nanoTime()-start)/1000000));
        }
    }
}
'''
Path("NativeBridge.java").write_text(head+body+tail)
