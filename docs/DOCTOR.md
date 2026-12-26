# Diagnóstico local de un equipo de desarrollo

En una pestaña normal del piloto 0.4.15 o posterior ejecuta lo siguiente.

```sh
neb doctor
```

Con Git y Python activos se esperan tres ciclos y `Doctor OK · quick`.
La prueba usa las herramientas de la APK, sin red ni ADB. En Linux requiere
`/usr/bin/git` y `/usr/bin/python3` con SQLite. Si falla en `tools`, revisa
`neb tool list` y `neb tool verify` en Android. Para reactivar herramientas
retiradas utiliza `neb tool install git` o `neb tool install python`.
El diagnóstico respeta la selección del usuario.

## Generar un informe

Usa una carpeta privada de prueba en el directorio personal. El nombre del
informe debe ser nuevo, terminar en `.jsonl` y contener únicamente letras
ASCII, números, puntos, guiones o guiones bajos. Se rechazan rutas, nombres
que comienzan por punto o guion, más de 80 caracteres y archivos existentes.

```sh
cd "$HOME"
neb doctor equipo.jsonl
```

Cada ciclo utiliza un directorio temporal nuevo. Abre un PTY, envía una
marca aleatoria a la shell del sistema, comprueba el dispositivo, la carpeta
y la salida 17. Crea un repositorio Git, lee del índice el mismo script que
añadió y ejecuta Python en modo aislado. El script escribe un número en
SQLite y lo lee desde otra conexión. Tres procesos de Nebula crean una
tarea de prueba, la ejecutan y comprueban su carpeta, duración y código 17.
El propio diagnóstico termina con código 0 al completar todos los ciclos.

El informe contiene plataforma, arquitectura del binario, modalidad,
número de ciclo y tiempos en milisegundos. Ante un error puede incluir la
fase afectada. No contiene comandos del equipo, texto de la terminal, rutas,
variables, números de serie ni datos de proyectos. Conserva el informe en
privado hasta revisarlo. El modo privado rechaza el diagnóstico. Al igual
que cualquier orden, su invocación puede quedar en una pestaña con historial.

## Ensayo de ocho horas

En un teléfono o tableta ARM64 de pruebas con carga suficiente, abre el
piloto y conserva la misma pestaña durante toda la prueba. Anota por separado
modelo, versión de Android, revisión, SHA-256 de la APK y condiciones de
energía. Usa datos ficticios. Elige un archivo distinto en cada ejecución.

```sh
cd "$HOME"
neb doctor --8h jornada.jsonl
```

El primer ciclo comienza de inmediato y el último después de ocho horas.
Son 481 ciclos, uno por minuto incluidos ambos extremos. Cada ciclo debe
terminar dentro de los 15 segundos siguientes a su hora prevista. El reloj
incluye la suspensión del dispositivo. No se impide que Android duerma
ni se recuperan ciclos omitidos. Un retraso, incluso por suspensión, deja
la prueba incompleta. Se conserva cada línea escrita y sincronizada antes
de una interrupción. Usar Ctrl+C o detener el servicio puede dejar una
carpeta temporal `.neb-doctor-*` con datos sintéticos de un ciclo en curso.

Durante el ensayo, utiliza otras tres pestañas con el [ejercicio de
desarrollo local](OFFLINE.md), cambia el foco, gira la pantalla, desconecta
y regresa. Comprueba el mismo PID de las shells, la salida pendiente y la
respuesta del teclado. Registra hora y resultado de cada interacción y
cualquier aviso de memoria, cierre o bloqueo. Completa la [ficha física](PRUEBA-ARM64.md).
El ensayo automatizado mide la continuidad de esta carga periódica. La
interacción, el consumo, la identidad del dispositivo y el comportamiento
del sistema requieren evidencia adicional.

## Revisar en el ordenador

Exporta solo el informe con [Archivos](FILES.md). Desde el repositorio o
el paquete del piloto, con Python 3.10 o posterior, usa el
[verificador](../android/tools/check-doctor.py).

```sh
python3 android/tools/check-doctor.py equipo.jsonl --mode quick
python3 android/tools/check-doctor.py jornada.jsonl --mode 8h
```

Se espera Android aarch64. Para emulación añade `--arch x86_64`. Para la
CLI en Linux x86_64 añade `--os linux --arch x86_64`. El verificador
rechaza ciclos ausentes o repetidos, tiempos incompatibles, campos extra,
plataformas equivocadas e informes sin cierre válido. Un informe JSONL
editable por el usuario no demuestra autenticidad ni distingue la
emulación de una máquina física con la misma arquitectura.

La CI usa la modalidad breve en tres emuladores y comprueba también que
al retirar Git se interrumpe la prueba. La [prueba de Linux](../tests/doctor.py)
ejercita cuatro clientes simultáneos, interrupción, aislamiento de tareas
y un calendario simulado para probar el verificador. La simulación queda
fuera de los resultados de ocho horas.
