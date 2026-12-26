# Nebula para Android · Terminal nativa

Cada pestaña local ejecuta `/system/bin/sh -i` sobre una pseudoterminal de Rust con
el usuario y permisos de la aplicación. Las operaciones sobre archivos y los
procesos son reales. El dispositivo no necesita Termux, root ni red para abrir
la consola. Requisitos iniciales de Android 10+ en ARM64 o x86_64.

## Instalar para un piloto

1. En [Nebula CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/workflows/ci.yml), elige una ejecución correcta de la versión interactiva y descarga `nebula-terminal`. Extrae el ZIP.
2. Verifica el archivo con `sha256sum -c app-debug.apk.sha256` en Linux. Instala `app-debug.apk` en un dispositivo de prueba. Con ADB puedes usar `adb install app-debug.apk`.
3. Abre **Nebula**, toca la pantalla para mostrar el teclado o conecta un teclado físico. Se inicia la shell en `$HOME`, una carpeta privada de la aplicación.

El artefacto `nebula-benchmark` se reserva para el
[ensayo de arranque](PERFORMANCE.md) en emuladores desechables de CI.
Utiliza `nebula-terminal` para las pruebas de uso diario.

**Importante para equipos.** Es una APK de depuración. No la distribuyas como
versión de producción ni guardes credenciales reales. Las claves de depuración
pueden cambiar entre ejecuciones de Actions. Si Android rechaza una actualización
por una firma distinta, desinstalar borra el directorio de trabajo. Antes de
desinstalar, guarda una copia en un equipo de confianza y comprueba que se
pueda leer. En una compilación depurable se puede copiar un proyecto de prueba
por USB desde el ordenador autorizado con ADB.

```bash
adb exec-out run-as dev.nebula.terminal.debug tar -cf - files/demo > demo.tar
tar -tf demo.tar
```

Este procedimiento requiere que exista `$HOME/demo`. No reemplaza una copia
cifrada y verificada. El despliegue general requiere identidad de firma estable,
migraciones, pruebas físicas de rendimiento, revisión de seguridad y recuperación
de datos, según el [plan de entrega](../ROADMAP.md).

## Comandos para comprobar cada dispositivo

| Objetivo | Comando |
|---|---|
| Ver sistema y arquitectura | `uname -sm` |
| Comprobar identidad y terminal | `id`, `tty`, `stty size` |
| Ver aplicaciones Toybox disponibles | `toybox` |
| Consultar herramientas instaladas | `command -v git`, `command -v python3`, `command -v bash` |
| Trabajar con archivos | `mkdir -p demo && cd demo`, `pwd`, `ls -la` |
| Interrumpir un proceso | `sleep 60` y luego **^C** |
| Consultar el código anterior | `echo $?` inmediatamente después del comando |
| Salir y conservar el resultado en pantalla | `exit 17` |

Ejemplo de una prueba sin descargas dentro de la consola:

```sh
cd "$HOME"
mkdir -p demo && cd demo
echo nebula | tr a-z A-Z > resultado.txt
cat resultado.txt
test "$(cat resultado.txt)" = NEBULA && echo OK
```

Android proporciona una variante de Linux con sus propias utilidades y
biblioteca Bionic. La APK incluye Git local, CPython y el editor en Rust.
Consulta la [guía de desarrollo sin conexión](OFFLINE.md) para crear el
primer repositorio y la matriz de compatibilidad. La
aplicación solicita acceso a Internet para [SSH y SFTP](SSH.md).
Este permiso también permite acceso a la red desde los programas
locales. No se pide acceso general al almacenamiento compartido. El
acceso a rutas del sistema y a procesos de otras aplicaciones está restringido.

## Conservar los proyectos antes de reinstalar

En **Paneles → Proyectos → Copias cifradas** guarda un documento externo
y [ensaya la restauración](BACKUPS.md). La carpeta de trabajo y los
paneles se recuperan bajo un nombre nuevo. Los archivos ocultos y el
historial de Git se deben conservar por separado.

## Abrir y compartir archivos

Desde una pestaña normal elige **Archivos** o usa **Ctrl + Mayús + F**.
El [explorador](FILES.md) recorre tu carpeta personal y abre el selector
de documentos de Android al importar o exportar. El acceso se limita al
documento seleccionado.

## Trabajar con un proyecto desde varias shells

El comando nativo `neb` de la APK incluye `new`, `list`, `cd` y `run`.
Crea una carpeta de prueba y registra el directorio actual una vez.

```sh
neb --version
mkdir -p demo && cd demo
echo prueba > entrada
neb new api
```

Abre una segunda pestaña. Estas órdenes funcionan desde otro directorio.

```sh
neb run api cat entrada | tr a-z A-Z
neb run api grep ausente entrada
echo $?
neb list
```

Se espera `PRUEBA`, luego código 1 por la búsqueda sin coincidencias.
`neb list` muestra el último código, tiempo y ruta por nombre. `neb cd api
subdir` cambia la ruta guardada, manteniendo el directorio de cada pestaña.
Los metadatos sobreviven al cierre de la app. El registro de `neb` no guarda
los argumentos ni la salida. En una tubería solo mide el programa pasado a
`neb run`. La barra inferior de la APK muestra el resultado interactivo
de la shell, que también se puede consultar con `echo $?`. La opción `neb session` de Linux queda fuera del binario integrado,
pues las sesiones vivas Android las gestiona el servicio de la aplicación.

## Uso

- Pulsa **＋** para abrir otra shell. Hasta 20 pestañas por servicio. Cada
  shell conserva su directorio, variables y tareas mientras vive. Comparten el
  mismo directorio privado de archivos.
- Abre **Paneles → Buscar pestaña** o pulsa **Ctrl + Mayús + K**. Escribe
  el nombre o el número de sesión. Consulta los [límites de los paneles](PANELS.md).
- La barra inferior se desplaza lateralmente. Incluye Escape, Tab, Ctrl+C,
  Ctrl+D, flechas y pegado. Las flechas arriba y abajo recorren comandos si la
  shell lo permite. Desliza para ver la salida anterior.
- Para encontrar el primer error de una compilación, abre **⋮ → Buscar en salida**
  o pulsa **Ctrl + Mayús + G**. Escribe el texto tal como aparece, incluidas
  las mayúsculas. **Anterior** empieza por la fila más reciente y **Siguiente**
  por la más antigua. Vuelve a abrir el diálogo con el resultado resaltado
  para continuar desde esa fila. Al llegar al extremo se vuelve al otro.
- Toca la barra de estado para volver al final sin escribir en la shell.
  Al teclear en la terminal también vuelves al final y la shell recibe
  las teclas. La búsqueda está disponible en pestañas locales activas,
  salvo las privadas. Consulta los [límites de memoria](EMULATION.md).
- Mantén pulsada la pantalla para seleccionar texto visible. Usa el menú **⋮**
  para pegar, cerrar una pestaña o abrir el diagnóstico. Revisa el contenido
  antes de pegar, especialmente si contiene varias líneas.
- **Registro** permite abrir una pestaña privada o guardar comandos en una
  pestaña con historial. El guardado está desactivado por defecto. Consulta
  la [guía de comandos](COMMANDS.md) antes de trabajar con datos sensibles.
- Al terminar una shell, la barra muestra su estado final. La combinación
  física Ctrl+Shift+C abre el selector de salida en pestañas no privadas.
  Ctrl+Shift+V muestra el pegado.
- Con teclado físico, Android puede entregar el acento y la letra por
  separado. La composición pendiente se descarta al cambiar de panel.
  Alt derecho conserva los símbolos de AltGr cuando los distingue la
  distribución de Android. Alt izquierdo envía Escape antes de la letra.
  Las flechas con Ctrl, Mayús o Alt usan el formato xterm. Comprueba
  tu distribución con la [prueba por panel](DOCTOR.md#entrada-por-panel).

- **⋮ → Teclas de función** muestra F1 a F12 para la sesión activa.
  Desliza para recorrer la barra y pulsa **ABC** para volver. La tecla F11
  física sin modificadores alterna la pantalla completa. La F11 táctil
  llega al programa. Inicio, Fin, Insert, Supr, Re Pág, Av Pág y las teclas
  de función admiten Mayús, Alt y Ctrl con secuencias xterm. Ctrl+Espacio
  envía el byte cero cuando Android entrega la combinación a la app.
  [Comprobar las teclas en el PTY](DOCTOR.md#teclas-especiales).

## Desconectar y volver a las mismas shells

Escribe `echo $$` y anota el PID de la shell. Ejecuta `sleep 15; echo listo-$$`,
elige **⋮ → Desconectar** y vuelve a abrir Nebula después de unos segundos.
Mientras el servicio siga vivo, verás el mismo PID, la salida pendiente, el
directorio y las variables de cada pestaña. También puedes volver desde la
notificación. **Detener sesiones** en la notificación cierra todas las shells
de inmediato. El menú de la app ofrece la misma acción con confirmación.
Al salir la última shell se retira la notificación. Su resultado sigue visible
mientras la pantalla esté conectada.

- Android 10 a 12 permite la notificación de servicio salvo que la hayas
  desactivado. El servicio arranca desde la app visible.
- Desde Android 13, elige **⋮ → Permitir notificaciones** para verla en el
  panel. Si deniegas el permiso, puedes detener las sesiones en la app. Android
  también muestra los servicios activos en el administrador de tareas.
- Desde Android 14, Nebula declara el tipo de servicio
  [specialUse](https://developer.android.com/develop/background-work/services/fgs/service-types#special-use)
  para terminales locales y SSH iniciadas por el usuario. La distribución por Google
  Play requiere justificar el uso y pasar revisión.
- El gestor es privado de la app. No hay acceso de otras apps, arranque
  automático al reiniciar ni bloqueo de suspensión. El ahorro de energía,
  Doze, límites de procesos hijos y políticas del fabricante pueden pausar
  tareas o terminar procesos. Apagar la pantalla no garantiza tiempo de CPU.
- Si se pierde el servicio con shells activas, la siguiente apertura manual
  muestra **Sesiones interrumpidas**. **Restaurar** abre shells nuevas en las
  últimas carpetas privadas guardadas. **Desde cero** abre una en HOME.
  **Salir** aplaza la decisión. Los archivos en `$HOME` se conservan hasta
  borrar los datos o desinstalar la app. La [guía de recuperación](RECOVERY.md)
  explica los límites y la migración de tareas a SQLite.

## Implementación y diagnóstico

La vista nativa de Kotlin dibuja celdas de la biblioteca MIT `vt100` en Rust.
Se eligió para probar pronto la emulación incremental de UTF-8, colores,
estilos, cursor, pantalla alternativa e historial acotado. El PTY y la
interpretación de bytes se ejecutan fuera del hilo de interfaz. Una tubería
despierta al trabajador al recibir entrada o un cambio de tamaño. La salida de
la terminal no tiene acceso automático al portapapeles.

La opción **Diagnóstico PTY** abre una pantalla aparte. El resultado esperado
es **20/20 · PTY OK**, una ruta `/dev/pts/…` y `exit 17`.

## Qué mide

La actividad de diagnóstico inicia un hilo de trabajo y carga `libneb_core.so`.
Cada ciclo envía un marcador aleatorio nuevo por el extremo maestro del PTY.
La shell del sistema comprueba sus tres descriptores, lee el marcador, responde
con un prefijo para distinguirlo del eco, imprime el terminal y el directorio
privado, y termina con código 17. Rust valida esos datos y recoge al hijo.
El diagnóstico limita el tiempo de intercambio y la cantidad de salida.

La prueba automática de 20 ciclos usa un programa fijo y no interpreta el marcador como código.
El puente comparte con la CLI la función de creación del PTY. No modifica la
terminal del proceso Android ni instala controladores de señales globales.
La pantalla de diagnóstico no admite comandos externos.

| Entorno | Evidencia | Límite |
|---|---|---|
| Linux + JVM | 20 ciclos, errores de inicio, recuento de descriptores y procesos hijos | No reproduce el aislamiento Android |
| APK en emulador API 35 x86_64 | Instalación, arranque desde Activity y resultado visible de 20 ciclos | No valida un SoC ARM ni todas las versiones |
| APK ARM64 | Biblioteca enlazada, empaquetada y firma del APK comprobada por CI | La ejecución física se registra por separado |

El artefacto `emulator-evidence` conserva una captura, el árbol de accesibilidad
y registros filtrados del emulador efímero. Las pruebas deben ejecutarse en un
emulador de pruebas, nunca con información personal.

## Prueba de entrada de Android

`android/emulator-test.sh` instala la app y un APK de instrumentación independiente
que existe solo para pruebas. `InputProbe` invoca el contrato del teclado Android,
comprueba los bytes de un archivo con acentos, cancela un pegado multilínea,
lo confirma en un segundo intento y verifica Ctrl+D, la retirada de la
notificación y su acción de parada. El script verifica teclas físicas simuladas,
rotación y Ctrl+C. Compara dos PID después de salir a Inicio, desconectar la
interfaz, apagar y encender la pantalla y volver a abrir la app. Comprueba
la detección de detención forzada y la lectura de un archivo tras abrir una
shell nueva. Los resultados se recogen en `emulator-evidence` de Actions.
No hay receptor de comandos de pruebas exportado en la app. El test usa un
emulador desechable, crea archivos y fuerza la detención de la app.

## Compilar en Linux x86_64

Se necesita Rust estable, JDK 17 o 21, SDK Android 35, Build Tools 35.0.0 y
NDK r27d, Python 3.11+, GNU make, tar, patch, curl y sha256sum. Define `ANDROID_HOME` y `ANDROID_NDK_HOME`.
Ejecuta en la raíz del repositorio.

```bash
rustup target add aarch64-linux-android x86_64-linux-android
cargo build --release --locked
bash tests/jni.sh
android/build-native.sh
(cd android && ./gradlew :app:assembleDebug :app:assembleDebugAndroidTest)
# Con un único emulador de pruebas iniciado y adb en PATH
android/emulator-test.sh
```

El APK se genera en `android/app/build/outputs/apk/debug/app-debug.apk`.
Las bibliotecas compiladas son archivos generados. Ejecuta de nuevo el script
nativo después de cada cambio de Rust. La primera compilación descarga las
fuentes y paquetes de Git, Python y JSch y verifica sus sumas SHA-256.
Puedes usar NEBULA_DOWNLOADS con la ruta absoluta a una caché local.

## Límites para los siguientes hitos

La prueba usa `/system/bin/sh` bajo la identidad de la aplicación. Esto no
demuestra que puedan ejecutarse herramientas descargadas en carpetas
escribibles, mantenerse procesos cuando Android termina la app ni acceder a los
archivos de Termux. Para la [herramienta incluida](TOOLS.md) se usa la misma
APK en los emuladores de Android 10 y 15. El artefacto de Android 10 se llama
`emulator-evidence-29` y contiene la prueba de la CLI y el servicio en primer
plano. La identidad de firma de producción se reserva para el flujo de entrega.

## Evidencia H03 · eb72297

[Ejecutar y compilar en GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51829288591) · [Captura original del emulador](h03-android15.png)

Android 15, API 35, x86_64. La aplicación mostró **20/20 · PTY OK**,
`/dev/pts/0`, salida 17 y directorio privado verificado. El registro de
fallos del emulador quedó vacío. El test de escritorio con JNI tampoco
detectó descriptores adicionales ni hijos pendientes. Las bibliotecas del
APK exportan el método JNI para AArch64 y x86_64. Pendiente prueba física ARM64.

SHA-256 del APK de esa ejecución, no de recompilaciones posteriores:

```text
38d187c78c046f49969df75e2867f871c5a36c2a6c2d3486fecdb386fa6d5acb
```
