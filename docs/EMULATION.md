# Emulación de terminal

## Decisión

Nebula mantiene `vt100 0.18.1` (MIT) para interpretar la salida de cada PTY
en Android y reconstruir la pantalla de `neb session attach`. Permite pasar
bytes fragmentados, acceder a celdas y atributos, limitar filas de historial y
producir una instantánea VT desde el mismo estado. La integración JNI ya
consumía esa cuadrícula.

Se evaluó también `alacritty_terminal 0.26.0` (Apache-2.0). Una crate de prueba
con las funciones opcionales deshabilitadas y `pub use alacritty_terminal::Term;`
pasó `cargo check --target aarch64-linux-android`. Esa comprobación cubre tipos y
dependencias, no enlazado ni ejecución en hardware. Migrar exigiría adaptar el
modelo de eventos, el acceso a celdas y la recuperación de pantalla. No se ha
medido una ventaja de rendimiento de una biblioteca sobre otra. Reconsiderar
la elección si el ajuste de líneas al cambiar el ancho resulta insuficiente.

## Límites y tratamiento de salida

- Se deshabilitan las características predeterminadas de `vt100` para evitar
  que `vte 0.15` habilite su búfer dinámico OSC. La configuración usada fija el
  búfer de estas secuencias en 1 024 bytes. Comprobar `cargo tree -e features -i vte`
  al añadir dependencias para evitar que otra vuelva a activar `vte/std`.
- El renderizador recibe texto y atributos procesados. No se implementan
  callbacks que lean o modifiquen el portapapeles por OSC 52. Esto cubre la
  vista Android y la instantánea regenerada. La CLI sigue transmitiendo los
  bytes en vivo al emulador anfitrión.
- Cada cuadrícula admite de 2 a 160 filas y de 8 a 320 columnas. El historial
  es de 2 000 filas por pestaña Android y 500 por sesión viva de la CLI.
  Reducir el ancho puede recortar filas existentes. Los programas interactivos
  reciben el nuevo tamaño para poder redibujar.
- Las pruebas no acreditan compatibilidad con todas las extensiones de xterm.
  El alcance es el conjunto de secuencias probado y la edición interactiva.

## Pruebas reproducibles

```bash
cargo test --locked terminal::tests
cargo build --locked --release
bash tests/jni.sh
timeout 60s python3 tests/live.py
```

Los casos de referencia verifican texto UTF-8 byte a byte, caracteres anchos y
combinados, color RGB, atributos, posición del cursor, selección entre filas,
borrado y pantalla alternativa. Se prueban un OSC 52 de 1 MiB, el límite del
historial y la reconstrucción de la pantalla en otro emulador tras redimensionar.

El test JNI en Linux ejecuta Vim mediante `vi` sobre la PTY, modifica un archivo,
cambia el tamaño de 32×110 a 18×54, comprueba el texto de la pantalla, guarda,
vuelve a la shell y verifica los bytes del archivo. La APK no incluye Vim.
