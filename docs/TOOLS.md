# Herramientas nativas para Android

## Cómo se distribuyen

La APK incorpora la CLI Rust `neb`, el editor, Git y un lanzador para
CPython. En Android 10+ las aplicaciones modernas tienen restricciones
para [ejecutar archivos escritos en sus propios directorios](https://developer.android.com/about/versions/10/behavior-changes-10#execute-permission).
Los binarios PIE para Bionic residen en `lib/<abi>/` del paquete. Gradle
configura la extracción de las bibliotecas por PackageManager. La shell
ejecuta los programas desde el directorio de bibliotecas instalado.
Los nombres y ubicaciones de los ejecutables quedan bajo control del
instalador de Android.

| Comando | Origen |
|---|---|
| `neb`, `neb edit` | `libneb_cli.so`, compilado con la característica Cargo apk-tools |
| `git` | `libneb_git.so`, Git 2.56.1 compilado con NDK r27d para la API 29 |
| `python3`, `python` | `libneb_python.so`, lanzador enlazado con la distribución de CPython 3.14.11 para Android |
| `sh`, `ls`, `tr` y otras utilidades | Sistema Android, según el fabricante |

La app añade `$HOME/.nebula-bin` al final de PATH. Solo crea enlaces
simbólicos hacia los programas instalados por PackageManager. No añadas
archivos a esa carpeta. `command -v git` muestra qué ejecutable elige la
shell si el sistema incluye otro con el mismo nombre. Git usa el editor
`neb edit` y los comandos integrados en el binario. La biblioteca estándar
de Python se lee desde `base.apk/assets/py314` mediante zipimport.
Los módulos nativos incluidos se cargan desde la carpeta instalada de la
arquitectura activa. La ruta de Python presupone una APK independiente
con la distribución habitual de carpetas de Android.

## Integridad, activación y actualizaciones

El [script de compilación](../android/tools/build.sh) fija las versiones
de las entradas oficiales y verifica el SHA-256 de cada descarga antes
de extraerla. Para cada ABI se genera una lista de huellas de los
ejecutables Git y Python y de sus dependencias instaladas. La lista se
incluye en el núcleo JNI y en la CLI antes de firmar el paquete. Android
verifica la firma del paquete al instalar. Al crear la interfaz, Nebula inicia
en un hilo de fondo la comparación de los archivos nativos con la lista.
La primera shell espera el resultado antes de publicar los enlaces. Si
el trabajo aún no ha comenzado, la shell puede iniciarlo. El resultado
se comparte solo durante la vida del proceso con la misma carpeta de
bibliotecas de la app. `neb tool verify` repite la lectura sin usar el resultado en caché.
La firma del paquete cubre también el núcleo, la CLI y los módulos Python
escritos en texto. Una huella aislada no identifica al firmante.

La [guía de uso](OFFLINE.md) explica la activación de las dos herramientas.
Una marca local conserva la decisión de retirarlas. Un bloqueo de carpeta
coordina las modificaciones desde varias pestañas. Cada acceso se publica
mediante renombrado. Al iniciar otra shell se vuelven a conciliar los
enlaces con el estado elegido, incluso si una operación se interrumpió
entre dos alias. Se conservan los archivos ordinarios que bloqueen un
nombre. Si la validación de una herramienta falla, no se activan sus
accesos y la shell del sistema sigue disponible.

Una actualización de versión requiere una APK con la misma identidad y
un código de versión compatible. Antes de actualizar, verifica una copia
externa del proyecto y termina las tareas. Ante un fallo después de
instalar, la vía prevista de recuperación es una APK del mismo propietario
con código superior, herramientas anteriores y esquema de datos compatible.
La [guía de actualización](UPDATES.md) explica las pruebas entre pilotos y los requisitos pendientes de H19 y H20.
Las firmas de depuración pueden cambiar entre ejecuciones de CI.
Desinstalar borra los archivos privados.

La retirada de comandos es una preferencia de uso. Los programas comparten
UID y acceso a las demás carpetas de Nebula. El servicio no aísla código
malicioso. Tampoco instala ejecutables descargados desde la terminal.

## Procedencia y licencias

- Git se distribuye como programa independiente bajo GPLv2. Dentro de la
  APK, `assets/tool-sources` contiene el archivo fuente original completo,
  el texto de licencia, el parche de compatibilidad con Bionic, el script de
  compilación y las instrucciones. El ajuste conserva la ejecución con
  varios hilos y omite dos llamadas de cancelación ausentes en Android.
- Los paquetes de Python proceden de [Python.org](https://www.python.org/downloads/release/python-31411/).
  En el mismo directorio de la APK están el lanzador, el inventario de
  extensiones, la licencia de Python y los avisos aplicables.
- Los avisos de bibliotecas Rust están en `assets/rust-notices.txt`.
  La licencia de la fuente Noto está en `assets/NotoSansMono-OFL.txt`.
  El catálogo y las licencias requieren una revisión final antes de 1.0.

Para examinar los materiales de compilación desde Linux, ejecuta

```sh
unzip -l app-debug.apk 'assets/tool-sources/*'
unzip -p app-debug.apk assets/tool-sources/NOTICE.txt
```
