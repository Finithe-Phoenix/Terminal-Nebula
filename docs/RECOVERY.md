# Recuperación de sesiones y tareas

## Qué sucede al volver

| Acción | Proceso | Datos disponibles |
|---|---|---|
| Cambiar de app o usar Desconectar con el servicio activo | Misma shell | Variables, directorio, salida y tareas en curso |
| Perder el servicio, forzar detención o reiniciar | Procesos nuevos después de pulsar Restaurar | Orden y selección de pestañas interrumpidas, últimas carpetas privadas disponibles, resultados de tareas con nombre |
| Elegir Desde cero | Una shell nueva en HOME | Archivos y tareas con nombre. Se reemplaza la disposición anterior |
| Elegir Salir en el aviso | Ninguno | La decisión queda pendiente para la próxima apertura |
| Detener sesiones voluntariamente | Ninguno | Se limpia la disposición. Las tareas con nombre se conservan |
| Borrar datos o desinstalar | Ninguno | Se pierde el almacenamiento privado. Puedes restaurar una [copia cifrada externa](BACKUPS.md) que hayas creado antes |

**Restaurar** crea una shell interactiva limpia por cada pestaña interrumpida.
Las shells que ya habían terminado aparecen en el aviso con su resultado,
sin volver a arrancar. Cuando la seleccionada había terminado se elige la primera
disponible. La terminal adapta el tamaño a la pantalla y al teclado actuales.
Una carpeta ausente, fuera del área de trabajo o sin permisos se sustituye por
`$HOME`. La reanudación automática de editores, transferencias, variables o
procesos después de un reinicio queda fuera de este mecanismo.

Si aparece **Temporal**, el servicio no logró leer la disposición anterior.
Las pestañas nuevas se mantienen en memoria y el servicio deja de escribir
en esa base hasta reiniciarse. Consulta la [guía de actualización](UPDATES.md)
para conservar los proyectos y comprobar la versión.

## Estado local de la aplicación

El servicio mantiene en memoria los procesos y la conexión con la interfaz.
El último registro confirmado en `databases/layout.db` contiene hasta 20
pestañas. El esquema 3 de SQLite conserva posición, número, selección,
directorio relativo al área privada, filas, columnas y resultado de la shell.
Añade el nombre de la pestaña, su posición en la cuadrícula, la orientación
y las proporciones de los divisores. Al actualizar desde los esquemas 1 o
2, SQLite reconstruye la tabla para ampliar la restricción de posiciones
de seis a veinte dentro de una transacción. El esquema 1 recibe valores
iniciales para los campos de panel que le faltan. La versión anterior de
la aplicación carece de soporte para el esquema 3. Una pestaña sin panel se
guarda con posición de panel -1. Consulta la [guía de paneles](PANELS.md).
Un resultado pendiente al arrancar otro servicio indica una interrupción.
Nunca se usa un PID guardado para decidir que una shell está viva.

Rust consulta el directorio del proceso hijo en `/proc` sin interpretar la
salida ni inyectar comandos. El sistema puede limitar esa consulta. La
aplicación usa entonces el último directorio conocido. El servicio agrupa los
cambios y confirma toda la disposición en una transacción fuera del hilo de
interfaz. Un cierre repentino puede perder el cambio más reciente que siga
en cola. El aviso de la versión anterior basado en un contador permite
iniciar una shell nueva si todavía no hay una disposición guardada.

La disposición omite la pantalla, las variables y las órdenes. Las pestañas
privadas quedan fuera de la recuperación. El [registro opcional de comandos](COMMANDS.md)
utiliza una base separada y las pestañas restauradas arrancan sin grabación. Las rutas y los nombres de tareas sí pueden revelar
información sobre proyectos. El almacenamiento es privado de la app y no
añade cifrado propio. Las herramientas que use la shell pueden escribir sus
propios archivos. No guardes credenciales reales en una APK de depuración.

## Si se daña una base local de Android

Para la disposición y el historial de comandos, Nebula sustituye el
manejador de corrupción de SQLite que puede eliminar la base afectada.
Si Android detecta corrupción, la operación falla y se avisa al usuario.
Cuando falla la lectura inicial de pestañas, las sesiones nuevas quedan
en modo temporal. No se guarda su disposición encima de la anterior.
Un fallo del historial no impide utilizar la shell.

Ante un aviso guarda el trabajo en otra ubicación de confianza. Conserva
la instalación, exporta los proyectos que sigan accesibles y verifica
una [copia externa](BACKUPS.md). Evita borrar datos o desinstalar.
Conservar el archivo da margen para diagnosticarlo. La medida no repara
una base dañada, no garantiza recuperar cada fila ni sustituye una copia.
El historial y la base de disposición quedan fuera de la exportación
de archivos. La base de tareas de la CLI tiene su propio mecanismo.

## Migración de tareas de la CLI

La primera operación de tareas abre `$NEBULA_HOME/sessions/tasks.sqlite3`.
Sin `NEBULA_HOME`, la base está en `$HOME/.nebula/sessions/tasks.sqlite3`.
La CLI usa SQLite integrado con Rust y un esquema versionado independiente
del de las pestañas. Se crea el archivo con modo 0600. Guarda hasta 1 024
tareas, con nombre de hasta 48 caracteres ASCII y ruta de hasta 4 096 bytes.
Cada tarea registra su última salida numérica y duración en milisegundos.
Desde 0.4.30 la migración a esquema 2 añade contador y fase en la misma
transacción. Las versiones que solo admiten esquema 1 rechazan esta base.
Un bloqueo por nombre serializa a los supervisores de la misma tarea.
Dos archivos por nombre alternan el bloqueo del intento. El supervisor
lo conserva hasta guardar el resultado. Si se pierde, [neb status](TASKS.md)
puede informar de un intento sin confirmar, incluso si el hijo sigue vivo. Las tareas distintas comparten transacciones cortas.
Si SQLite está ocupado mientras se abre la base, la CLI cierra esa conexión y
vuelve a intentar la apertura durante unos tres segundos. La espera se limita
a la preparación de la base. La CLI nunca vuelve a ejecutar por sí sola un
comando que ya arrancó.

1. Deja terminar las tareas de la versión anterior y respalda el directorio
   privado antes de cambiar de versión.
2. Ejecuta `neb list`. Al crear la base se importan los archivos `*.state` existentes en una
   sola transacción. Los originales se conservan. Un registro inválido
   cancela la migración y comunica qué archivo revisar. Comprueba que cada
   nombre, ruta y resultado coincidan con los datos anteriores.
3. A partir de ese momento, usa la nueva CLI para escribir resultados.
   Cambiar los archivos antiguos no modifica SQLite. Una versión de esquema
   desconocida se rechaza. Volver a un binario antiguo dejaría invisibles
   las modificaciones posteriores a la migración.

Si se agota el almacenamiento, conserva los archivos de la base y su diario
juntos. Libera espacio antes de repetir la lectura. Un programa puede haber
terminado aunque falle el guardado de su resultado. Comprueba sus efectos
antes de repetirlo.

## Pruebas

- `cargo test --locked` y `cargo test --locked --features apk-tools` ejercitan
  la importación indivisible, el rechazo de versiones desconocidas, el límite
  de tareas y la recuperación después de terminar un escritor sin confirmar.
  La prueba de disco lleno limita las páginas de SQLite para generar
  `SQLITE_FULL` sin llenar el disco anfitrión.
- `python3 tests/task_status.py` comprueba la migración del esquema 1 y la
  pérdida de supervisión con el comando todavía en ejecución.
- `python3 tests/parallel_tasks.py` comprueba la migración simultánea, diez
  escritores con 500 ejecuciones, 170 lecturas, rutas Unicode y la integridad
  de SQLite. Acepta como argumento la ruta de la CLI compilada en Linux.
- `bash tests/jni.sh` tras la compilación de release comprueba el directorio
  del hijo, la apertura desde una subcarpeta y el rechazo de una ruta externa.
- En Android 10 y 15 la instrumentación crea dos bases de prueba con
  nombres aleatorios, escribe datos, cierra los archivos y altera su cabecera.
  Exige errores de lectura y escritura y compara todos los bytes después
  de cada operación. Al final restaura los archivos de ensayo desde las
  copias intactas y comprueba los registros originales.
- La instrumentación Android provoca un conflicto de unicidad y comprueba
  que los datos previos sobreviven. Los emuladores desechables prueban la
  recuperación con carpetas distintas, selección, salida 17, un directorio
  eliminado y un archivo que debe contener una sola línea. El reinicio de
  Android 10 está restringido al emulador de GitHub Actions.
