package dev.nebula.terminal;

public final class NativeBridge {
    private native String backup(String home, String request, byte[] pass, int fd);

    public static void main(String[] args) throws Exception {
        System.loadLibrary("neb_core");
        System.out.print(new NativeBridge().backup(args[0], args[1],
            System.in.readAllBytes(), Integer.parseInt(args[2])));
    }
}
