# H14 · Del editor de Android a un repositorio en Linux

[Código 22399f2](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/22399f24eaa6855ffc5de18363d55d588b0d2954) · [GitHub Actions, cinco trabajos correctos](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51865633406) · [Guía de uso y compatibilidad](../OFFLINE.md)

APK de depuración 0.4.1-offline, código de versión 10. SHA-256
`a62f9f34cd97d5a9beb98c024ac3337975b3a587aa5bb8cbbcf2332c9cbdc03d`.
Los tres emuladores x86_64 ejecutaron la misma APK con Git 2.56.1,
CPython 3.14.11 y el editor de Rust. La aplicación carece del permiso
de Internet. Las descargas de dependencias ocurren al compilar en CI.

![Prueba Python, commit y ejecución desde HEAD en tableta Android 15](git-local.png)

## Prueba sin conexión

Desde la interfaz se verificaron los binarios, la búsqueda de herramientas,
la versión del catálogo y la retirada y reactivación de Git. Se ejecutaron
`git --version` y `python3 -V`. En una carpeta nueva se inicializó la rama
main con identidad local de prueba. Se creó check.py desde `neb edit`, se
guardó con Esc y W y se comparó el archivo con el texto esperado.

Se ejecutó el script con una tubería hacia `tr`. Python importó sqlite3,
json y math, obtuvo 40320 para el factorial de 8 y pasó una aserción sobre
la suma de una lista. Git registró el script, mostró la rama y recuperó
el contenido desde HEAD para ejecutarlo en Python. Por último se exportó
el repositorio con `git bundle create`. El ejecutor Linux clonó cada archivo
de Git y verificó tanto `git fsck --full` como la igualdad byte a byte del
script con la copia del emulador.

| Plataforma | Commit local de prueba | Clonación y comparación en Linux |
|---|---|---|
| [Android 10, teléfono](android10.txt) | `6eb250d` | Correctas |
| [Android 15, teléfono](phone.txt) | `834c7b2` | Correctas |
| [Android 15, tableta](tablet.txt) | `f01bd42` | Correctas |

[Catálogo y versiones](toolchain.png) · [Editor en teléfono](editor.png) · [Git en Android 10](android10.png) · [Prueba de la interfaz](../../android/terminal-test.py)

## Integridad y recuperación

- [Android 10](package-install.txt) aceptó los datos de una actualización
  de prueba que se abandonó antes de confirmar. Después rechazó una copia
  alterada dentro del ejecutable Git por firma inválida. El SHA-256 del
  paquete instalado se comprobó antes y después de cada operación. El
  [ensayo del instalador](../../android/tools/install-test.py) solo se
  ejecuta en un emulador desechable de Actions.
- La [inspección de la APK](abis.txt) tras verificar la firma encontró
  51 archivos ELF por ABI, todos alineados a 16 KiB. Se compararon las
  49 huellas de las herramientas y sus dependencias con los valores de
  cada cliente Rust. Se comprobó también el código fuente de Git incluido.
  El [verificador](../../android/tools/verify-apk.py) usa Python y readelf.
- En Linux, una prueba de catálogo simuló una retirada interrumpida,
  un alias ausente y un archivo alterado. Otra [prueba con PTY](../../tests/editor.py)
  cubrió acentos, flechas, permisos, conflicto de escritura, descarte,
  enlaces, tamaño máximo y restauración de la terminal.
- La primera [ejecución de CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51864856213)
  había creado los tres commits pero esperaba una salida de Git sin
  decoración de rama. Se corrigió el test para exigir la indicación de
  HEAD en main y distinguir la salida del script leído desde Git.

## Alcance

La actualización del catálogo usa las herramientas incluidas en la APK.
El ensayo cubre cancelación y rechazo por integridad. La actualización real
entre dos versiones con firma permanente se probará en H19 y H20. El
[modelo de distribución](../TOOLS.md) detalla versiones y licencias.
La APK ARM64 está compilada e inspeccionada. Sigue pendiente la
[prueba en hardware](../PRUEBA-ARM64.md). No se ha validado el rendimiento
para despliegues de producción.
