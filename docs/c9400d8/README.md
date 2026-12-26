# H15 · Llevar un proyecto de la terminal a otro equipo

[Código c9400d8](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/c9400d833f4cae398469739074bf38d919d29847) · [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51870638753) · [Guía de archivos](../FILES.md)

Piloto de depuración 0.4.2-files, código de versión 11. SHA-256 de la APK
`62690652321059596004537ec7453128820638a13a05e177d18aee6fe356aa26`.
Los emuladores usan x86_64. [Inspección de ARM64 y x86_64](abis.txt).

![Vista previa de check.py y archivos de la sesión en tableta Android 15](files-preview.png)

## De la shell al selector y de vuelta a Git

La [prueba de interfaz](../../android/terminal-test.py) creó un repositorio
sin conexión desde una shell de Nebula y guardó el commit en un bundle.
Antes de abrir el explorador, el ejecutor Linux clonó el bundle, comprobó
`git fsck --full` y comparó el script con el de Android.

Desde la carpeta de esa misma terminal, la prueba abrió `check.py`, guardó
un comentario y descartó una segunda edición. El archivo de Git se abrió
como binario. El selector de Android guardó una copia en Descargas y la
importó en una subcarpeta nueva. Se compararon todos los bytes con el
bundle original. Se intentó importar el mismo nombre y se canceló una
nueva selección. Ambas veces se volvió a comparar la copia. Al regresar
a la shell, `git bundle verify` confirmó la integridad del repositorio.

| Plataforma emulada | Prueba de interfaz | Prueba de permisos y transferencia |
|---|---|---|
| Android 10, teléfono | [Registro](android10.txt) | Solo selector del sistema |
| Android 15, teléfono | [Registro](phone.txt) | [Resultado](phone-probe.txt) |
| Android 15, tableta con texto al 130 % | [Registro y TOML](tablet.txt) | [Resultado](tablet-probe.txt) |

[Selector de Android](files-picker.png) · [Binario en teléfono](files-binary.png) · [Copia importada en Android 10](files-import.png)

En tableta se hizo además el recorrido de H12 desde **Proyectos**.
Se exportó `Muestra.toml`, se movió la configuración original fuera del
catálogo de pruebas y se volvió a importar el documento de Android.
La comparación byte a byte confirmó la recuperación de la configuración.

## Permisos y fallos

- La [prueba instrumental](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/c9400d8/android/app/src/androidTest/kotlin/dev/nebula/terminal/FileProbe.kt)
  utiliza un proveedor privado de la APK de pruebas, con un usuario
  Android distinto. Se concedió acceso al documento, se importó con
  el nombre `café 日本 🦀.txt`, se revocó el permiso y se comprobó que
  ya no se podía abrir el origen. La copia local siguió intacta.
- La edición de una revisión antigua falló sin sobrescribir otra escritura.
  Al cancelar una importación tras el primer MiB no quedó archivo parcial
  en el destino. Otra importación completó los 12 MiB y se bloqueó la
  edición en la vista previa. También se rechazó la ruta `../big`.
- Las [pruebas de Rust](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/c9400d8/src/files.rs)
  cubren enlaces, cambio de ruta durante la copia, UTF-8 en el límite
  de la vista previa, proveedor sin respuesta, destino ocupado, archivos
  por encima de la cuota y copia de datos binarios en ambos sentidos.
- En la [primera integración](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51869528364)
  fallaron la inicialización del proveedor de prueba y la espera de la
  notificación con TalkBack. Se aisló el proveedor en Java y se esperó
  a que Android publicara la notificación. En la siguiente ejecución,
  un aviso de Pixel Launcher bloqueó el foco de teclado en el teléfono
  Android 15. Se repitió ese trabajo con la misma APK.

## Entrega entre dos usuarios y límites

El [ensayo con la CLI de Linux](../../tests/handoff.py) crea dos directorios
personales temporales y transfiere solo el bundle y el TOML. Se comprobó
el mismo commit, un árbol limpio, cuatro rutas de paneles, la ejecución
del script de Python y el rechazo de una segunda importación. Los
cambios sin commit y los archivos sin seguimiento quedaron en el origen.

El selector se probó en Descargas. No se certifican proveedores en la
nube. Una exportación interrumpida puede dejar una copia externa parcial.
El explorador no sustituye una copia de seguridad. Falta la
[prueba en dispositivos ARM64](../PRUEBA-ARM64.md) y la actualización
con firma de producción.
