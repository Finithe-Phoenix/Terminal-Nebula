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

## Carga de salida

En una pestaña normal de prueba con 0.4.28 o posterior ejecuta

~~~sh
cd "$HOME"
neb doctor --load-1m minuto.jsonl
~~~

Durante un minuto se escribe la secuencia de 1 a 1 000 una vez por segundo.
Se esperan 60 000 líneas y el mensaje «Carga OK». El ensayo desplaza la
salida anterior. Usa una terminal dedicada y mantén la app visible. Ctrl+C
interrumpe la prueba. El informe incompleto se rechaza y para repetir se
necesita otro nombre.

Para revisar el informe de Android ARM64 en un ordenador, exporta el
archivo con **Archivos** y ejecuta desde la raíz del repositorio

~~~sh
python3 android/tools/check-load.py minuto.jsonl --seconds 60
~~~

La variante larga, `neb doctor --load carga.jsonl`, dura 32 minutos y
se usa para la [comparación de batería](PERFORMANCE.md#energía).
Ambas variantes requieren salida a una terminal. Guardan arquitectura,
sistema operativo, tiempo desde el arranque y tiempos de escritura del
generador. No registran texto de la sesión. La escritura en el PTY y
la presentación de un cuadro en pantalla son mediciones diferentes.
El informe se completa al finalizar. Si se pierde un intervalo de un
segundo, se interrumpe la prueba sin emitir de golpe los lotes atrasados.

## Ensayo de diez minutos

Consulta los [resultados en Android 10 y 15](57e33cf/README.md).
Desde 0.4.25 puedes comprobar el comportamiento del equipo con la
misma cadencia de la jornada larga. En una pestaña normal ejecuta

~~~sh
cd "$HOME"
neb doctor --10m sesion.jsonl
~~~

Se esperan 11 ciclos desde el minuto 0 hasta el minuto 10. La prueba
termina con `Doctor OK · 10m`. Para inspeccionar el archivo en un ordenador
usa `python3 android/tools/check-doctor.py sesion.jsonl --mode 10m`. El
verificador distingue las tres duraciones. El diagnóstico de diez minutos
sirve para detectar problemas antes del ensayo de ocho horas.

Los dos ensayos programados calculan cada plazo desde el inicio con
`CLOCK_BOOTTIME`. Antes se usaba una espera relativa que podía prolongarse
después de una suspensión aunque el dispositivo ya estuviera despierto.
Ahora se espera hasta la hora absoluta de cada ciclo con el mismo reloj
que se usa para comprobarla. Nebula no despierta el dispositivo ni solicita
permisos de alarma. Un ciclo que exceda su plazo deja el informe incompleto.

En Actions los trabajos `android-session` y `android-session-10` usan cuatro
paneles en Android 15 y 10 x86_64. La primera shell ejecuta el diagnóstico.
Al terminar los ciclos 1, 4 y 7 se cierra la interfaz, se comprueba el
servicio en primer plano y se espera al ciclo siguiente. Se mide el tiempo
de arranque del proceso además del PID para detectar una reutilización
del número. Al volver se comprueban variables locales independientes,
el índice de Git, un cálculo con Python y una tarea con salida 17 en las
otras tres shells. La prueba termina comprobando los cuatro destinos del
teclado. El PSS se muestrea en ocho puntos del proceso de la aplicación.
Estas muestras no incluyen el consumo conjunto de todas las herramientas.

Descarga `emulator-session` y `emulator-session-29` junto con `nebula-terminal`
de la misma revisión. Con las carpetas extraídas y el repositorio en esa
revisión, verifica los resultados con

~~~sh
python3 android/session_check.py emulator-session nebula-terminal/app-debug.apk "$(git rev-parse HEAD)" 35
python3 android/session_check.py emulator-session-29 nebula-terminal/app-debug.apk "$(git rev-parse HEAD)" 29
~~~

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

## Entrada por panel

Desde el piloto 0.4.17 se puede revisar la entrada sin ADB, red, Git ni
Python. Usa una pestaña normal de prueba en una carpeta privada. Antes de
empezar, copia estas dos líneas sin salto final.

```
#1
#2
```

Ejecuta las siguientes órdenes en el primer panel.

```sh
cd "$HOME"
neb doctor --input 1 p1.jsonl
```

1. Escribe **café1** y pulsa Intro. El texto escrito permanece oculto.
   También se admite el acento combinado. Cada paso tiene tres minutos.
2. Cuando lo pida, pulsa Tab, luego la flecha izquierda y después Ctrl+A.
   Espera a ver la siguiente instrucción antes de pulsar otra tecla.
3. Usa **Pegar** y confirma las dos líneas. El diagnóstico comprueba que
   llegaron dentro de los marcadores de pegado de la terminal. No pulses
   Intro al pegar.
4. Cuando aparezca **Cambia tamaño**, gira el dispositivo, ajusta el
   divisor o cambia el zoom hasta cambiar filas o columnas. Pulsa Intro.
   Se espera **Entrada OK · 1** y código 0.

Para cancelar, pulsa Ctrl+C. Una entrada equivocada pide Ctrl+C para
descartar el resto de las pulsaciones antes de volver a la shell. Si
caduca el tiempo, comprueba dónde está el prompt antes de seguir.
El informe incompleto se conserva. Repite con otro nombre. Las pruebas
de Ctrl+C sobre un proceso, Ctrl+D al salir y cancelación del pegado
se realizan por separado en la [ficha física](PRUEBA-ARM64.md).

### Cuatro procesos en la tableta

Inicia una prueba en cada panel y cambia el número y el archivo para
cada uno. Por ejemplo, el cuarto usa `neb doctor --input 4 p4.jsonl`
y pide **café4**. Alterna con Ctrl + Mayús + 1 a 4 antes de escribir.
Comprueba que solo avanza el panel elegido. Repite tras rotar y en
ventana múltiple, con archivos nuevos. Anota qué teclado, distribución
y método de cambio de foco usaste. Comprueba además `@`, `{`, `}`
y la barra vertical en el editor. El comportamiento de AltGr depende
del mapa físico elegido en Android.

Cada informe registra plataforma, arquitectura del ejecutable, número
elegido, pasos terminados y dos tamaños del PTY en filas y columnas.
No guarda el contenido escrito o pegado. Una pestaña con historial
puede conservar la orden de inicio. Revisa los informes antes de
exportarlos con Archivos. Para validarlos en un equipo con Python
ejecuta desde el repositorio una de las siguientes órdenes.

```sh
python3 android/tools/check-input.py p1.jsonl
python3 android/tools/check-input.py p1.jsonl p2.jsonl p3.jsonl p4.jsonl
```

Se exige Android aarch64 por defecto. Para Linux x86_64 añade
`--os linux --arch x86_64`. La validación revisa la estructura, el
orden, el cambio de tamaño y la presencia de paneles distintos al
recibir cuatro archivos. Se puede simular la entrada y editar el JSON.
El informe por sí solo no acredita un teclado físico, el origen de los
eventos, la simultaneidad ni la identidad del dispositivo.

## Teclas especiales

Desde 0.4.26, conecta el teclado físico, abre una terminal normal y ejecuta

~~~sh
cd "$HOME"
neb doctor --keys 1 teclas1.jsonl
~~~

Espera cada indicación. Pulsa el número del panel, F1, Mayús+F5, Ctrl+Inicio, Insert, Alt+Supr, Ctrl+Espacio y F12, en ese orden. Para el último paso abre **⋮ → Teclas de función** y toca **F11** en la barra de Nebula. Desliza la barra horizontalmente si hace falta. **ABC** devuelve las teclas configuradas. El mensaje de éxito es «Teclas OK · 1».

El diagnóstico compara los bytes en el PTY sin guardar el texto recibido. Ctrl+C cancela. Si una combinación abre un menú del sistema o cambia el idioma del teclado, anótalo con el modelo y la distribución. Android puede interceptarla antes de que llegue a la app. Usa otro nombre de archivo para repetir la prueba.

Para probar el foco, inicia el diagnóstico en los cuatro paneles cambiando el número y el nombre de archivo en cada uno. Alterna el foco al completar cada paso. Exporta los informes y compruébalos en el ordenador desde la raíz del repositorio.

~~~sh
python3 android/tools/check-input.py --mode keys teclas1.jsonl teclas2.jsonl teclas3.jsonl teclas4.jsonl
~~~

Se acepta un informe o cuatro con identificadores distintos. El verificador exige Android ARM64 por defecto. El informe documenta los bytes reconocidos. Hace falta registrar por separado el origen físico de las pulsaciones. Conserva también la [prueba de escritura, pegado y tamaño](#entrada-por-panel).

### Modo de terminal en Android 10

En el [ensayo de compatibilidad](eccc740/README.md) una imagen de Android 10
rechazó el cambio de modo con vaciado automático de la entrada. Para scripts
propios que trabajen directamente con el PTY en Python 3.14, pide el cambio
inmediato y restaura el modo anterior al terminar.

~~~python
import sys
import termios
import tty

fd = sys.stdin.fileno()
anterior = tty.setraw(fd, termios.TCSANOW)
try:
    dato = sys.stdin.buffer.read(1)
finally:
    termios.tcsetattr(fd, termios.TCSANOW, anterior)
print(dato.hex())
~~~

En modo crudo, Ctrl+C se lee como un byte. Este ejemplo consume un solo byte.
Usa una tecla ASCII sin modificadores. El cambio inmediato conserva cualquier
entrada ya pendiente. Los diagnósticos de Nebula en Android descartan la
entrada disponible de forma acotada al entrar y al salir de ese modo.
