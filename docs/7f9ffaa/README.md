# Comandos y sesiones simultáneas en 0.4.29

[Revisión 7f9ffaa](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/7f9ffaa4257298a4dade9ca38f4b00a4780d7251) · [Primera ejecución de Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/52007630680) · [Comandos y límites](../LINUX.md)

El catálogo comprueba 109 nombres. Los recuentos incluyen los programas localizados por Nebula y pueden diferir de lo que una shell ofrece en su PATH o como funciones internas.

- [Linux ARM64](arm/native.txt) localizó 102 nombres. [Linux x86_64](host.txt) localizó 96. En ambos se comprobaron argumentos literales, 4 MiB por una tubería, señales, códigos y el [ejemplo del equipo](../../examples/linux.sh).
- [Android 10 emulado](phone29/linux.json) localizó 79 nombres, entre ellos Git y Python 3 de la APK y la función rev de Toybox. Al retirar Git, la [consulta conjunta](phone29/disabled.json) conservó Python. El [ensayo con un archivo TAR](phone29/native.png) comprobó los archivos extraídos y el estado de grep. [Registro](phone29/offline.txt).

## Veinte proyectos

En Linux x86_64, 20 directorios con espacios y acentos compartieron la base de tareas. Cada 30 segundos se iniciaron 20 clientes que ejecutaron grep, sort, Python o una shell mediante `neb run` y `neb linux`. Un lector nuevo comprobó los 20 estados en JSON después de cada ronda. La última ronda se inició diez minutos después de la primera. La ronda más larga duró 197 ms, incluida la lectura.

Se comprobaron 252 estados 0, 84 búsquedas sin coincidencias con estado 1 y 84 salidas explícitas con estado 17. La verificación de integridad de SQLite pasó. Es una prueba de concurrencia de la CLI, independiente del ensayo de ocho horas en Android.

[Registro de 420 ejecuciones](concurrent.jsonl) · [CLI utilizada](binary.txt)

Para repetir la prueba con una compilación local usa Python 3.11+ sobre Linux y ejecuta desde la raíz

~~~sh
cargo build --locked --release
python3 docs/7f9ffaa/many_projects.py target/release/neb
~~~

## Desconexión de la interfaz

En el [primer trabajo de Android 15](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/52007630680/job/160806718607) el [ensayo de cuatro sesiones](first-session.txt) se detuvo en el primer control de desconexión. El servicio seguía en primer plano y mostraba `hasBound=true` después de una espera fija de un segundo. La captura posterior mostraba el escritorio. Ese intento queda sin validar.

La prueba revisada observa los registros de actividades activas y el vínculo al servicio hasta doce veces por muestra. Una lista vacía, una actividad de Nebula visible o un cliente aún conectado impiden aceptar la muestra. El servicio debe permanecer en primer plano. Se conservan las comprobaciones de PID, hora de inicio y duración.
