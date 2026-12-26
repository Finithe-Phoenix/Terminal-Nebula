# Pruebas del piloto 0.4.16 · Sesiones bajo carga y primer dibujo

[Revisión del experimento](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/1882b3d3e2df11157bb9c8d35eb7b18fa3d45dd7)
· [Ejecución de Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51929555191)
· [Piloto instalable](../322f564/README.md)

La revisión de medición conserva el código del piloto interactivo y
cambia el observador, el lanzador de pruebas y el tratamiento de las
muestras. Las tres CLI coincidieron byte por byte con las del piloto.
Los certificados de depuración pueden cambiar entre ejecuciones. No es
necesario reinstalar el piloto para usar los informes.

## Diez minutos en Linux x86_64

El [ensayo](linux-stress.py) creó 20 repositorios temporales y una shell
por repositorio. Cada 30 segundos conectó un cliente interactivo a cada
shell. Cada cliente consultó Git y ejecutó un programa Python mediante
`neb run`. El programa validó el directorio y la variable de la shell,
registró el número de ciclo y salió con un código previsto entre 0 y 18.
Se usaron un usuario de sistema y 20 sesiones independientes.

En [600,255 segundos](linux-stress.txt) se completaron las 20 conexiones
iniciales y 400 reconexiones. Coincidieron los 20 PID originales y los
estados de 420 tareas. Los registros de Python conservaron los números de
ciclo en orden sin huecos ni duplicados. La consulta de integridad de
SQLite pasó en cada una de las 21 rondas. Se verificó que los clientes
devolvieran el control al terminal y que al finalizar se retiraran los
sockets y se recogieran los procesos gestores.

Para repetir el ensayo en Linux usa Python 3.11 o posterior, Git, una shell
POSIX, PTY, sockets Unix y la CLI para la arquitectura del equipo. Requiere
diez minutos. Con el binario del [artefacto](artifacts.sha256) desde la
raíz del proyecto ejecuta lo siguiente.

```sh
python3 docs/1882b3d/linux-stress.py ./neb-linux-x86_64
```

El [ejecutor Linux ARM64](runner.txt) pasó las [pruebas de sesiones y
tareas](native.txt). La [segunda comparación de verificación](verification.json)
dio una mediana de 34,02 ms en e58f47d y 10,73 ms en 1882b3d. Se usaron
los 49 archivos ARM64 de la misma APK sin firmar en ambos clientes.
El resultado de diez minutos corresponde únicamente al equipo x86_64.

## Incidencias que motivaron los nuevos controles

La ejecución de esta revisión tuvo fallos en Android 15. La prueba de
historial comparaba la distancia registrada al cerrar el buscador con la
distancia después de compactar. El registro de Android indica actividad
del teclado en ese intervalo. La aserción combinaba distancia y consulta,
por lo que el fallo por sí solo no distingue qué valor cambió. Una
[prueba local de Rust añadida después](history-unit.txt) demuestra que
al variar el número de filas la distancia cambia incluso cuando la
primera línea visible y la selección siguen intactas. El nuevo control
valida el texto de la coincidencia tras la animación y toma la referencia
de distancia justo antes de compactar. Exige conservar la consulta, el
resaltado, la distancia y el contenido del cuadro durante la compactación.

La prueba de copia falló al leer desde el ordenador los 1 049 600 bytes
del archivo de origen, antes de crear la copia. ADB informó de una
desconexión. La revisión siguiente comprueba el tamaño y SHA-256 en cada
emulador, transfiere el documento cifrado con `adb pull` y compara su
huella con la del ordenador antes y después de reinstalar y al transferir
al segundo dispositivo. No se incluye el documento ni su contraseña en
los artefactos.

## Primer dibujo en Android 15 x86_64

La prueba de arranque completó 120 aperturas alternadas. Se verificaron
los [tiempos originales](startup.json) contra la APK medida y se recalcularon
los [intervalos](intervals.json). Cada una de las 60 parejas conservó la
instancia de actividad, los procesos de la app y de la shell y la variable
local en el retorno. Los registros de cierres y ANR de este trabajo estaban
vacíos. Las dos incidencias anteriores pertenecen a trabajos separados.

| Modalidad | Observaciones | Mediana | p95 | Fuera de objetivo |
|---|---:|---:|---:|---:|
| Inmediata, frío | 30 | 559,53 ms | 718,58 ms | 25 |
| Aplazada, frío | 30 | 559,86 ms | 821,51 ms | 29 |
| Inmediata, retorno | 30 | 88,01 ms | 103,29 ms | 1 |
| Aplazada, retorno | 30 | 88,47 ms | 113,45 ms | 1 |

En los 30 arranques en frío experimentales se cancelaron en total 178
intentos de dibujo. El primer predibujo con prompt precedió al foco de
ventana en 27 de ellos, frente a cuatro de la referencia. En las series
inmediata y aplazada, el foco se observó a los 518,10 ms y 540,08 ms de
mediana. El límite de 100 ms se aplica a las decisiones de cancelar.
El planificador puede entregar el pase siguiente después de ese plazo.

En ocho de los 15 bloques de cuatro aperturas en frío, la media de los
dos arranques experimentales fue menor que la de los dos inmediatos.
La diferencia de las medianas de todas las muestras fue de 0,33 ms y
el p95 de la alternativa fue 102,94 ms mayor. En los retornos no se
canceló ningún dibujo. La comparación no justifica cambiar el piloto.
La variabilidad del emulador y la espera del foco merecen una medición
independiente en Android ARM64 físico.

Desde la raíz del repositorio ejecuta el siguiente comando para repetir
el análisis. El [protocolo](../PERFORMANCE.md#inicio-en-frío-y-regreso-a-una-sesión-viva)
explica también la comprobación contra las dos APK. Para esa comprobación
usa la revisión 1882b3d y los artefactos de esa ejecución.

```sh
python3 docs/1882b3d/intervals.py
```
