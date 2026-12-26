# Entrada durante una reconexión en Linux

Se usó el ejecutable neb-linux-x86_64 de la [compilación 92265af](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51935562211).
Su SHA-256 fue f68d70507aa5d90217f484a5797c38dcd459d6e78923dcd0e570087b045b2f37.
Se ejecutó el [ensayo ampliado](../../tests/live.py) localmente contra ese
artefacto. La [salida](live-input.txt) corresponde a Linux x86_64.

Se inició una shell en cada uno de cuatro PTY. Cada una recibió una
palabra acentuada con el número del panel, una tabulación, la flecha
izquierda y Ctrl+A. Se desconectaron los cuatro clientes cuando la
prueba pedía el pegado. Se recuperaron en orden inverso, verificando
que el terminal volviera a habilitar el pegado entre marcadores. Cada
uno recibió dos líneas, un cambio de tamaño y la tecla Intro. Se
compararon el código de salida, el PID de la shell y las dimensiones
que registró el programa en el PTY.

Pasaron los 40 diagnósticos de las diez rondas. Cada shell mantuvo su PID.
En el primer prototipo de la prueba, la segunda vuelta podía leer la
respuesta anterior en la pantalla recuperada. La versión corregida espera
la marca de la ronda actual y el PID antes de continuar. La [prueba por
panel](../DOCTOR.md#entrada-por-panel) en la tableta requiere además
observar qué panel tiene el foco y qué teclado se utilizó.

El [ejecutor Linux ARM64](runner.txt) completó también las [pruebas
nativas](linux-arm64.txt) de la CLI con cuatro PTY, tareas en paralelo
y 100 reconexiones. El ensayo ampliado de 40 reconexiones durante
la entrada se integra en Actions en la revisión siguiente.

## Repetición

Desde la raíz del repositorio en Linux con Python 3.11 o posterior y el
ejecutable del artefacto neb-cli, usa

~~~sh
chmod +x neb-linux-x86_64
python3 tests/input.py ./neb-linux-x86_64
python3 tests/live.py ./neb-linux-x86_64
python3 tests/editor.py ./neb-linux-x86_64
~~~

La [comparación de las dos compilaciones Android](comparison.json)
dio el mismo SHA-256 de APK sin firmar. Cambiaron los dos ejecutables de
Nebula por arquitectura frente al piloto 322f564. Se comprobó la
[alineación de los 102 ELF](native.txt). Se identificaron omisiones en
los avisos de terceros al revisar el paquete. El [control de avisos](../../android/licenses/README.md)
se incorpora a partir de 0.4.18. Para las pruebas de equipo usa el piloto
con los avisos actualizados.

## Entrada en Android 15 emulado

Pasaron los 20 trabajos de Actions. Se abrió una pestaña normal y se
invocó el diagnóstico con el teclado de la app. Los informes del
[teléfono](phone-35-input.jsonl) y la [tableta](tablet-35-input.jsonl)
registraron las seis comprobaciones en x86_64. Al cambiar el zoom, el
teléfono pasó de 19 filas por 36 columnas a 16 por 29 y la tableta de
21 por 106 a 19 por 97. Los registros de fallos y de falta de respuesta
de la aplicación estaban vacíos en ambas pruebas.

Los casos de composición de acentos y AltGr usaron valores de teclado
sintéticos. En otra [prueba con cuatro paneles](panels.txt) se mantuvieron
los cuatro PID y los destinos de las pulsaciones tras rotar. Sigue
pendiente observar el comportamiento del mapa físico de Android y del
teclado externo en ARM64.

~~~sh
python3 android/tools/check-input.py docs/92265af/phone-35-input.jsonl --arch x86_64
python3 android/tools/check-input.py docs/92265af/tablet-35-input.jsonl --arch x86_64
~~~
