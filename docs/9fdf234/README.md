# H17 · Recuperar un proyecto después de reinstalar Nebula

[Código 9fdf234](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/9fdf234c1d499966a98c2e78ea74408b45bb109a) · [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51881368238) · [Prueba de reinstalación](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51881368238/job/160402605287) · [Guía de copias](../BACKUPS.md)

Una copia creada en Android 15 permitió recuperar el proyecto Equipo
después de desinstalar e instalar la APK. El mismo documento también
permitió abrir los tres paneles en otro emulador con Android 10.

| Tras reinstalar en Android 15 | Tras importar en Android 10 |
|---|---|
| ![Vista previa del proyecto restaurado en API 35](restored-35.png) | ![Vista previa del proyecto restaurado en API 29](restored-29.png) |
| [Registro de Android 15](backup-35.txt) | [Registro de Android 10](backup-29.txt) |

## Prueba de aceptación

1. La [prueba de interfaz](../../android/tools/backup-test.py) creó un
   proyecto de ensayo con tres paneles, dos archivos visibles, elementos
   ocultos y un archivo llamado `token.txt`. La vista previa incluyó
   dos archivos, el tema verde y los datos de un servidor SSH ficticio.
2. El selector de Android guardó en Descargas un documento age de
   1 051 070 bytes. Nebula lo volvió a abrir y verificar. Tras reinstalar
   en el emulador desechable, el archivo externo seguía intacto y el
   proyecto privado ya no existía.
3. Una contraseña errónea impidió restaurar. Con la correcta, se revisó
   el contenido antes de crear la carpeta. La prueba aceptó recuperar
   la apariencia y el borrador SSH. Comprobó que no hubiera perfiles
   activos ni comandos de arranque.
4. En ambos emuladores se comprobó que el archivo de estado contenía
   `ok` y que la huella SHA-256 del archivo binario coincidía con la
   original, `e80d1cd74ece52cfb410c8a42fffb0013a8e89e89f81db5f071d705ef7ac9f51`.
   Se abrieron los tres paneles tras revisar las rutas de la captura.
5. En Android 15 se editó el archivo de estado recuperado y se repitió
   la restauración con el mismo nombre. Nebula rechazó el destino
   existente y conservó el cambio.

Las pruebas del [motor Rust](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/9fdf234/src/backup.rs)
cubren también corrupción, truncamiento, rutas inseguras, duplicados,
enlaces y límites del formato.

## Alcance

APK de depuración 0.4.4-backup, versión 13. SHA-256
`510ffff20e24b250d5e2b260f960fb37134b7f9dbf16e4f730113179eb636a33`.
Se inspeccionaron [ambas arquitecturas](abis.txt) y el puente JNI de
copias. Las dos ejecuciones fueron x86_64 en emuladores. Quedan pendientes
[las pruebas en ARM64 físico](../PRUEBA-ARM64.md) y el consumo de memoria
en una tableta. Solo se probó el proveedor local Descargas.

Antes de reinstalar, verifica una restauración y guarda por separado
el historial Git, los archivos ocultos que necesites y la contraseña.
Revisa los archivos visibles por si contienen secretos. Consulta los
[límites y exclusiones](../BACKUPS.md).
