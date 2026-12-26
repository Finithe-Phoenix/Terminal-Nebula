# Emulación de terminal

## Decisión

Nebula mantiene `vt100 0.18.1` (MIT) para interpretar la salida de cada PTY
en Android y reconstruir la pantalla de `neb session attach`. Permite pasar
bytes fragmentados, acceder a celdas y atributos, limitar filas de historial y
producir una instantánea VT desde el mismo estado. La integración JNI ya
consumía esa cuadrícula.

La [copia local de vt100](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/main/vendor/vt100/NEBULA.md)
añade acceso de solo lectura por fila. El buscador reutiliza una sola
cadena para leer las filas recientes con formato. Así evita desplazar
la pantalla por todo el historial y reservar celdas vacías. Solo se
mueve la vista al encontrar una coincidencia. El renderizador localiza
cada fila visible una vez antes de recorrer sus columnas.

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
- Cada cuadrícula admite de 2 a 160 filas y de 8 a 320 columnas. La CLI
  conserva 500 filas por sesión viva. En Android se mantienen las últimas
  2 000 filas desplazadas con sus atributos de terminal.
  Reducir el ancho puede recortar filas existentes. Los programas interactivos
  reciben el nuevo tamaño para poder redibujar.
- Las pruebas no acreditan compatibilidad con todas las extensiones de xterm.
  El alcance es el conjunto de secuencias probado y la edición interactiva.

## Salida larga en Android

Las pestañas locales normales y con registro añaden hasta 98 000 filas
anteriores en texto plano. El límite de 4 MiB por pestaña se aplica a
los bytes de ese texto. Los índices, la capacidad de las asignaciones,
los cuadros visibles y las filas con formato requieren memoria adicional.
Cuando se alcanza la cuota se descartan primero las páginas más antiguas,
de 256 filas cada una. Las líneas largas o partidas pueden reducir
la cantidad de líneas completas que se pueden consultar.

El buscador recorre las filas en el hilo de cada PTY. Acepta entre 1 y 256
bytes UTF-8 por consulta, distingue mayúsculas y busca una coincidencia
por fila física. No une filas ni interpreta expresiones regulares. Las
filas antiguas se dibujan con los colores predeterminados. El motor recibe
el texto visible de la fila descartada por `vt100` y elimina los atributos
de color antes de almacenarla. Una consulta nunca se escribe en la PTY.

El historial sigue a la shell al desconectar la interfaz mientras el
servicio continúa activo. Se pierde al terminar el servicio. No se incluye
en la base de datos ni en las copias. El borrado del desplazamiento con
`CSI 3 J` descarta también las filas antiguas. Limpiar solo la pantalla
puede dejar el historial intacto. Una salida nueva quita el resaltado.
Las pestañas privadas y SSH conservan solo el tramo reciente en memoria.
La pantalla alternativa de editores y otras aplicaciones no alimenta
el historial largo. La búsqueda está desactivada en esos tres casos.

## Cuando Android pide memoria

Al recibir un aviso de memoria, incluso al ocultarse la interfaz, el servicio
despierta el hilo de cada PTY. Ese hilo compacta las filas recientes fuera
de la vista y los espacios sin usar de las páginas antiguas. El proceso
conserva la búsqueda, la posición y el contenido de la terminal. No escribe
la salida en disco. Android aún puede terminar la aplicación sin aviso.
En ese caso se aplica la [recuperación de sesiones](RECOVERY.md).

## Pruebas reproducibles

```bash
cargo test --locked terminal::tests
cargo test --locked terminal::history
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

## Entrada con un lector detenido

Cada sesión Android tiene dos colas en memoria. La interfaz admite hasta
32 KiB pendientes por terminal. Rust admite 128 KiB adicionales antes del
PTY o del socket. El diálogo de pegado mantiene el límite de 32 000 bytes
antes de agregar los marcadores de pegado. Las cuotas se miden en bytes
UTF-8, no en número de caracteres.

En 0.4.26, un lector detenido podía provocar una excepción de JNI en la
quinta entrega de 32 000 bytes y terminar la sesión. Desde 0.4.27 el hilo
propietario conserva el lote entero hasta que haya espacio en Rust. El sondeo
sigue atendiendo salida, desplazamiento, cambios de tamaño y cierre. Solo
el hilo de esa sesión puede ocupar el espacio disponible. JNI comprueba
el tamaño antes de copiar el arreglo y conserva cualquier excepción Java
ya pendiente.

Si aparece «Entrada rechazada», el envío rechazado no se añadió a la cola.
Espera a que el programa vuelva a leer. Comprueba lo que ya recibió antes de
reintentar el envío rechazado. Para archivos grandes usa **Archivos** o SFTP.
Desconectar la interfaz conserva la cola de una sesión viva. Cerrar la
sesión o perder el proceso descarta lo pendiente. Una desconexión SSH no
autoriza retransmitir comandos. Los límites de línea del programa o del
controlador de terminal también pueden recortar texto.

### Verificación

- La prueba de socket de Rust satura la conexión local, verifica que la
  salida y el cambio de tamaño funcionan y compara los bytes tras reanudar.
- La prueba JNI de Linux usa una shell real y Python en modo crudo. Rechaza
  un arreglo de 128 KiB más un byte y verifica 256 000 bytes en ocho lotes.
- En los emuladores Android, los trabajos de historial detienen la lectura,
  desconectan y vuelven a abrir la interfaz con la cola llena. Reintentan el
  lote rechazado, comparan los ocho lotes con acentos y marcadores y exigen
  el mismo PID al ejecutar la siguiente orden. El resultado se registra
  como NEBULA_INPUT_PRESSURE_OK en history.txt.

~~~sh
cargo test --locked --lib remote_stall
cargo build --release --locked
bash tests/jni.sh
~~~
