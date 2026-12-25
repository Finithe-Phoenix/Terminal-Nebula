# Nebula Lab · Diagnóstico Android

La primera APK comprueba que una app Android normal puede crear y cerrar una
pseudoterminal desde Rust. No pide permisos, no necesita red y no acepta
comandos del usuario. La consola interactiva llegará en H06.

## Probar en una tableta

1. En [Nebula CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/workflows/ci.yml), abre una ejecución exitosa que incluya el trabajo `android`.
2. Descarga el artefacto `nebula-diagnostic` y descomprime el ZIP.
   Incluye `app-debug.apk` y `app-debug.apk.sha256`. El APK tiene bibliotecas
   para ARM64 y x86_64. Requiere Android 10 o posterior.
3. Instala el APK de prueba y abre **Nebula Lab**. El botón permite repetir el
   ciclo. El resultado esperado es **20/20 · PTY OK**, una ruta `/dev/pts/…`
   y `exit 17`. El código 17 es intencional.
4. Para documentar una prueba física bastan modelo, Android, arquitectura y
   resultado. Ante un fallo, anota el ciclo y el mensaje visible sin incluir
   datos personales.

El paquete de diagnóstico es `dev.nebula.terminal.debug`. Las ejecuciones de
CI pueden usar distintas claves temporales de depuración. Si Android rechaza
una actualización por firma incompatible, conserva cualquier dato importante
antes de desinstalar la versión de prueba. Esta APK no crea proyectos de usuario.

Con ADB se puede verificar e instalar el paquete desde el directorio extraído.

```bash
sha256sum -c app-debug.apk.sha256
adb install app-debug.apk
adb shell am start -W -n dev.nebula.terminal.debug/dev.nebula.terminal.MainActivity
```

## Qué mide

La actividad Kotlin inicia un hilo de trabajo y carga `libneb_core.so`.
Cada ciclo envía un marcador aleatorio nuevo por el extremo maestro del PTY.
La shell del sistema comprueba sus tres descriptores, lee el marcador, responde
con un prefijo para distinguirlo del eco, imprime el terminal y el directorio
privado, y termina con código 17. Rust valida esos datos y recoge al hijo.
El diagnóstico limita el tiempo de intercambio y la cantidad de salida.

La prueba usa un programa fijo y no interpreta el marcador como código.
El puente comparte con la CLI la función de creación del PTY. No modifica la
terminal del proceso Android ni instala controladores de señales globales.
La pantalla inicial usa vistas nativas de Kotlin para probar el puente con pocas
dependencias. El diseño de la terminal interactiva se decide en H06 y H10.

| Entorno | Evidencia | Límite |
|---|---|---|
| Linux + JVM | 20 ciclos, errores de inicio, recuento de descriptores y procesos hijos | No reproduce el aislamiento Android |
| APK en emulador API 35 x86_64 | Instalación, arranque desde Activity y resultado visible de 20 ciclos | No valida un SoC ARM ni todas las versiones |
| APK ARM64 | Biblioteca enlazada, empaquetada y firma del APK comprobada por CI | La ejecución física se registra por separado |

El artefacto `emulator-evidence` conserva una captura, el árbol de accesibilidad
y registros filtrados del emulador efímero. Las pruebas deben ejecutarse en un
emulador de pruebas, nunca con información personal.

## Compilar en Linux x86_64

Se necesita Rust estable, JDK 17 o 21, SDK Android 35, Build Tools 35.0.0 y
NDK con soporte de API 29. Define `ANDROID_HOME` y `ANDROID_NDK_HOME`.
Ejecuta en la raíz del repositorio.

```bash
rustup target add aarch64-linux-android x86_64-linux-android
cargo build --release --locked
bash tests/jni.sh
android/build-native.sh
(cd android && ./gradlew :app:assembleDebug)
# Con un único emulador de pruebas iniciado y adb en PATH
android/emulator-test.sh
```

El APK se genera en `android/app/build/outputs/apk/debug/app-debug.apk`.
Las bibliotecas compiladas son archivos generados. Ejecuta de nuevo el script
nativo después de cada cambio de Rust.

## Límites para los siguientes hitos

La prueba usa `/system/bin/sh` bajo la identidad de la aplicación. Esto no
demuestra que puedan ejecutarse herramientas descargadas en carpetas
escribibles, mantenerse procesos cuando Android termina la app ni acceder a los
archivos de Termux. H13 requiere una prueba independiente con una herramienta
empaquetada y dos versiones de Android. La identidad de firma de producción
no debe usarse en este flujo.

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
