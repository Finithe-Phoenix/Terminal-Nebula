# Compatibilidad de copias entre las dos versiones

La [prueba](interchange.py) carga cada biblioteca Rust en un proceso Java
independiente y utiliza el [puente JNI](NativeBridge.java) de copias de
Nebula. Se ejecutó en Linux x86_64 con OpenJDK 21.0.13 y una contraseña
aleatoria de un solo uso que viaja por la entrada estándar. Los datos
sintéticos se generan en un directorio temporal.

El informe de revisión de los dos lectores coincidió. Se probó la creación,
vista previa y restauración en ambos sentidos. Cada transferencia conservó
seis archivos con nombres Unicode, una carpeta vacía y el ajuste de tema.
Se compararon los 1 196 612 bytes recuperados. La prueba incluye archivos
vacíos y de 65 535, 65 536 y 65 537 bytes. Se comprobó que el archivo
oculto `.env` quedó excluido. En el [registro](interchange.txt) aparece la
huella del manifiesto revisado. La vista previa no escribió en el destino.

## Repetición en Linux

Desde el repositorio que contiene ambas revisiones, en una carpeta nueva
para las dos compilaciones y con Rust 1.101.0 y JDK 21, ejecuta lo siguiente.

```sh
testdir=$(mktemp -d)
git worktree add --detach "$testdir/old" e58f47df52517199d8d2002ee6c866bff4474fb6
git worktree add --detach "$testdir/new" 322f5644a1df4d314c6fb7ee6e0edafe147bd887
for v in old new; do
    (cd "$testdir/$v" && cargo build --locked --release --features backup --lib --target-dir target)
    cp "$testdir/$v/target/release/libneb_core.so" "$testdir/$v/"
done
```

Indica la ruta al script del paquete del piloto si el directorio actual
es otro. Ejecuta la prueba con las comprobaciones de Python habilitadas.

```sh
python3 docs/322f564/compat/interchange.py "$testdir/old" "$testdir/new"
```

Este resultado cubre el formato de copia y su interfaz JNI. Para comprobar
la restauración desde el selector de documentos y los permisos de los
proveedores hay que ensayar la APK en Android.
