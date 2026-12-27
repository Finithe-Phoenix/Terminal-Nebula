# Terminal Nebula

[Plan de entrega 1.0 y seguimiento de hitos](ROADMAP.md) · [Copias cifradas](docs/BACKUPS.md) · [Pruebas de reinstalación](docs/9fdf234/README.md) · [Acceso SSH y SFTP](docs/SSH.md) · [Prueba de conexión](docs/7b05f83/README.md) · [Explorador de archivos](docs/FILES.md) · [Pruebas de archivos](docs/c9400d8/README.md) · [Git y Python sin conexión](docs/OFFLINE.md) · [Pruebas de desarrollo local](docs/22399f2/README.md) · [Proyectos de equipo](docs/WORKSPACES.md) · [Pruebas de proyectos](docs/84efbca/README.md) · [Cuatro paneles en Android](docs/f47bac7/README.md) · [Teléfono, tableta y TalkBack](docs/c5993c5/README.md) · [Estado de comandos y privacidad](docs/0ad14e8/README.md) · [Recuperación en Android 10 y 15](docs/cd4cdef/README.md) · [Sesiones y tareas](docs/463079d/README.md) · [Prueba física ARM64](docs/PRUEBA-ARM64.md)

Terminal para Android con núcleo en Rust. Hay dos formas de probar el proyecto.

- **Android 10+** — [Nebula](docs/ANDROID.md) abre una shell nativa por pestaña en el directorio privado de la app. Usa el intérprete y las utilidades del sistema, sin root ni Termux.
- **Linux** — La CLI `neb` ofrece una shell interactiva y guarda el estado de sesiones con nombre. Usa Rust estable (1.89 o posterior). Actions entrega la CLI para x86_64 en `neb-cli` y para [Linux ARM64](docs/PERFORMANCE.md#verificación-de-herramientas-en-linux-arm64) en `neb-linux-arm64`.

[Carga de salida en 0.4.28](docs/DOCTOR.md#carga-de-salida) · [Entrada con lector detenido en 0.4.27](docs/d6bce0d/README.md) · [Teclas F1–F12 en 0.4.26](docs/c4a2fe9/README.md) · [Diez minutos con cuatro sesiones en 0.4.25](docs/57e33cf/README.md) · [Recorrido integral 0.4.24](docs/24dce76/README.md) · [Teclado y arranque 0.4.24](docs/f2a92ef/README.md) · [Automatización y primer cuadro 0.4.23](docs/61866c8/README.md) · [Arranque y comandos entre pestañas 0.4.22](docs/94b9d62/README.md) · [Persistencia y arranque 0.4.21](docs/3431c84/README.md) · [Pruebas de arranque 0.4.20](docs/b7ed3be/README.md) · [Ficha interactiva ARM64](docs/Ficha-ARM64.html) · [Nebula Piloto para equipos](docs/PILOT.md) · [240 aperturas y consumo en reposo](docs/3790145/README.md) · [Pruebas de entrada, avisos y rendimiento de 0.4.18](docs/d8306f7/README.md) · [Resultados del piloto 0.4.16 y Linux ARM64](docs/322f564/README.md) · [Ensayo de actualización con firma temporal](docs/e58f47d/README.md) · [Compilación y firma privada](docs/RELEASE.md) · [Resultados del diagnóstico](docs/3100c48/README.md) · [Diagnóstico del equipo](docs/DOCTOR.md) · [Resultados de actualización en Android 10 y 15](docs/feb03c2/README.md) · [Comprobar una actualización](docs/UPDATES.md) · [Desplazamiento con 100 000 líneas](docs/69ce3af/README.md) · [Latencia del teclado y cambio de pestaña](docs/341ca9f/README.md) · [Veinte sesiones y avisos de memoria](docs/b06f6b6/README.md) · [Memoria al buscar en Android 10 y 15](docs/8ab94aa/README.md) · [Búsqueda en 100 000 líneas y menú compacto](docs/de9d783/README.md) · [Prueba de 20 terminales en Android](docs/8779f2d/README.md) · [Mediciones de rendimiento](docs/PERFORMANCE.md) · [Arranque en frío y en caliente](docs/662e38e/README.md) · [Resultados de dibujo en Android 15](docs/cc5950d/README.md)

## Piloto de teléfono y tableta

[Preparar y revisar los informes ARM64](docs/REVISION-ARM64.md) · [Ficha sin conexión](docs/Ficha-ARM64.html)

## Comandos nativos para equipos

[Guía de Linux](docs/LINUX.md) · [Ejemplo de procesamiento de registros](examples/linux.sh) · [Mediciones de 0.4.28](docs/3a4f2aa/README.md)

En las APK de CI desde 0.4.31, `neb --version` muestra la versión de la CLI, la de la APK y la revisión de Git. Para comprobar un instalador antes de usarlo sigue la [guía del equipo](docs/REVISION-ARM64.md).

Desde 0.4.29 puedes consultar 109 nombres, verificar los requisitos de una tarea y ejecutar la herramienta seleccionada en Android o Linux.

~~~sh
neb linux --check git python3 grep sort tar
neb linux git --version
neb linux python3 -V
neb linux --json
~~~

## Probar en Android

Instala `app-debug.apk` desde el artefacto `nebula-terminal` de [Nebula CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/workflows/ci.yml). Toca la terminal para mostrar el teclado y escribe los comandos de uno en uno.

```sh
uname -s
tty
mkdir -p demo && cd demo
echo nebula | tr a-z A-Z > prueba.txt
cat prueba.txt
toybox
```

El resultado esperado incluye `Linux`, la ruta del PTY, `NEBULA` y la lista local de utilidades Toybox. La disponibilidad cambia según la imagen de Android. El menú **⋮ → Diagnóstico PTY** conserva la prueba de 20 ciclos.

Escribe `neb doctor` para comprobar PTY, Git, Python, SQLite y la lectura del código de salida. Para revisar el teclado y el tamaño de una pestaña, usa [la prueba por panel](docs/DOCTOR.md#entrada-por-panel) con `neb doctor --input 1 p1.jsonl`.

Prueba `neb tool verify`, `git --version` y `python3 -V`. Abre `neb edit check.py`, escribe `print("Hola")` y pulsa **Esc** seguido de **W**. Ejecuta `python3 check.py`. La [guía de desarrollo sin conexión](docs/OFFLINE.md) incluye el primer commit y la exportación de un repositorio a Linux.

Con `neb new demo` registra el directorio actual. En otra pestaña, `neb run demo cat prueba.txt` ejecuta la tarea allí. `neb list` muestra resultados, duración y ruta. Desde 0.4.30, [`neb status demo`](docs/TASKS.md) indica si el intento más reciente está en curso, terminó, falló al arrancar o quedó sin confirmar. Usa `neb status demo --json` en scripts. `neb list --json` conserva el último resultado guardado. [Herramientas de la APK](docs/TOOLS.md).

Antes de reinstalar, usa **Paneles → Proyectos → Copias cifradas**. [Verifica la restauración](docs/BACKUPS.md) y conserva Git y los archivos ocultos por separado.

Abre **Archivos** desde el menú o pulsa **Ctrl + Mayús + F**. Puedes editar texto, importar documentos y [exportar un repositorio Git sin cable](docs/FILES.md).

Abre **⋮ → SSH y SFTP** para conectarte a un equipo de pruebas. [Comprueba la huella y registra tu clave pública](docs/SSH.md) antes de iniciar la terminal remota. El permiso de Internet se extiende también a las herramientas locales.

Prueba `echo $$`, elige **⋮ → Desconectar** y vuelve a abrir Nebula. Mientras el servicio siga vivo, cada pestaña conserva su PID, su directorio y la salida. **⋮ → Detener sesiones** cierra las shells. Tras una interrupción, **Restaurar** abre shells nuevas en las carpetas guardadas. [Recuperación y migración a SQLite](docs/RECOVERY.md).

Puedes mantener hasta 20 pestañas. Con **Ctrl + Mayús + K** o **Paneles → Buscar pestaña** escribe un nombre o número como `#7`. Cuando Android pide memoria, Nebula compacta el historial sin cerrar las pestañas. Android puede limitar los procesos y la memoria disponibles.

Para revisar una compilación larga, busca el mensaje de error con **Ctrl + Mayús + G** o **⋮ → Buscar en salida**. La pestaña local conserva hasta 100 000 filas en memoria. La cantidad depende del tamaño del texto. [Uso y límites](docs/EMULATION.md).

Abre **Paneles** (◫) y elige **Cuadrícula 2 × 2** para ver cuatro shells. Cada una tiene su propio PID y tamaño. Toca un panel o usa **Ctrl + Mayús + 1** a **4** para cambiar el destino del teclado. [Guía de paneles](docs/PANELS.md).

En una pestaña normal prueba un proyecto con cuatro carpetas. Pulsa **Abrir proyecto** en la vista previa.

```sh
cd "$HOME"
mkdir -p equipo/backend equipo/pruebas equipo/logs equipo/docs
neb workspace save Desarrollo equipo/backend equipo/pruebas equipo/logs equipo/docs
neb workspace open Desarrollo
```

También puedes guardar los paneles visibles con **Paneles → Proyectos**. Para llevar el proyecto a otro dispositivo, exporta el TOML y copia los archivos por separado. La [guía de proyectos](docs/WORKSPACES.md) incluye una [plantilla compartida](examples/Equipo.toml) y explica cómo revisar los comandos antes de ejecutarlos.

Abre el engranaje para cambiar el tema, la fuente y las teclas. Prueba **Ctrl + Tab** para cambiar de pestaña, **Ctrl + rueda** para ampliar y **F11** para pantalla completa. Para enviar F11 al programa, pulsa **⋮ → Teclas de función → F11**. [Guía de apariencia y atajos](docs/APPEARANCE.md).

La barra inferior muestra el código y la duración. **Registro** permite buscar comandos guardados, filtrar errores y marcar favoritos. El guardado de texto requiere abrir una pestaña con historial y confirmarlo. [Modos de pestaña y privacidad](docs/COMMANDS.md).

Esta compilación de depuración es para evaluación interna. Lee las [limitaciones y precauciones del piloto](docs/ANDROID.md) antes de usar datos de trabajo.

## Desconectar y reanudar en Linux

```bash
cargo build --release --locked
export PATH="$PWD/target/release:$PATH"
neb session new backend
neb session attach backend
```

Pulsa **Ctrl+]** para separarte de la shell. Usa `neb session capture backend`
para ver lo ocurrido y `neb session attach backend` para volver al mismo proceso.
La [guía de sesiones vivas](docs/SESSIONS.md) detalla límites y comandos.
El gestor de Linux y el servicio privado de la APK mantienen sesiones independientes.

## Abrir una shell interactiva en la CLI Linux

Desde una terminal con teclado y salida interactivos, ejecuta

```bash
cargo run --release -- shell
```

Nebula crea una pseudoterminal (PTY) independiente. Usa `$SHELL` si está
definida. En su ausencia usa `/bin/sh` en Linux o `/system/bin/sh` en Android.
El tamaño de la ventana se propaga al programa activo. Prueba `tty`, cambia
el tamaño de la ventana y ejecuta `stty size`. Para probar Ctrl+C ejecuta
`sleep 30` e interrúmpelo. Usa `exit` para volver a la terminal anterior.

Con `neb shell backend` se abre la sesión ya creada en su directorio guardado.
Al salir se registra el resultado de la shell completa. Por ejemplo, con
`exit 17` verás 17 en `neb list`. El bloqueo de esa sesión dura hasta salir.
La forma sin nombre usa el directorio actual y no escribe estado.

## Probar dos directorios guardados

Desde la raíz del repositorio ejecuta en Bash

```bash
cargo build --release --locked
neb="$PWD/target/release/neb"
"$neb" new backend
"$neb" new frontend
"$neb" cd backend src
"$neb" run backend pwd
"$neb" run frontend pwd
"$neb" run backend sh -c 'exit 17'
"$neb" list
```

La primera sesión apunta a `src` y muestra el código 17. La segunda se
queda en la raíz y muestra 0. Cada llamada inicia un proceso independiente.
Para volver a usarlas, omite los comandos `new`.

## Qué conservan los comandos de directorio

Cada sesión guarda su directorio y el resultado del último programa que
terminó (código y duración en milisegundos). La base SQLite se encuentra en
`~/.nebula/sessions/tasks.sqlite3`. Para cambiar la ubicación define
`NEBULA_HOME` con una ruta absoluta privada y de confianza. La primera
apertura importa los registros anteriores y conserva los originales.
Las escrituras usan transacciones y un bloqueo por sesión. Mientras se ejecuta un
programa, `list` muestra el último resultado guardado.

Los nombres admiten de 1 a 48 letras ASCII, dígitos, guiones y guiones bajos.
`run` pasa argumentos directamente al programa y devuelve su código de salida.
Si no puede iniciarlo, informa del error y conserva el resultado anterior.
La base de tareas de la CLI omite los argumentos y la salida. El historial del shell anfitrión
puede conservar los comandos que escribas.

Usa `neb cd` para cambiar el directorio persistente. Los cambios dentro de un
shell hijo, las variables de entorno y los procesos activos no se restauran.
En `neb shell`, cerrar el cliente puede terminar la shell. Para reconectar
al mismo proceso usa `neb session new` y `neb session attach`.

## Verificación

```bash
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
cargo build --release --locked
python3 tests/task_status.py
python3 tests/parallel_tasks.py
python3 tests/editor.py
timeout 65s python3 tests/workspace.py
python3 tests/interactive.py  # Linux, Python 3.11+
timeout 60s python3 tests/live.py  # Linux, sockets Unix
bash tests/jni.sh            # JDK 17 o 21, Vim (vi), seq
bash tests/perf-host.sh      # Linux, JDK 17 o 21, seq, timeout
rustup target add aarch64-linux-android
# Con el NDK instalado, SQLite también necesita el compilador C de Android.
tools="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin"
export CC_aarch64_linux_android="$tools/aarch64-linux-android29-clang"
export AR_aarch64_linux_android="$tools/llvm-ar"
cargo check --locked --target aarch64-linux-android
```

El flujo **Nebula CI** se ejecuta en pushes, pull requests y de forma manual.
Usa el NDK del runner para enlazar el ejecutable ARM64 (API 29). El artefacto
`neb-cli` contiene los dos binarios. Tras descomprimirlo puede hacer falta
restaurar el permiso de ejecución con `chmod +x`. El trabajo `android-build` genera
`nebula-terminal` (APK y SHA-256). Los trabajos de emulación generan
`emulator-evidence` y `emulator-evidence-29` (capturas y resultados).
Las instrucciones de descarga y compilación están en la [guía Android](docs/ANDROID.md).
