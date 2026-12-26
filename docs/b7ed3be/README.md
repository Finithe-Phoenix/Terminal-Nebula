# Apertura de la base de pestañas · 0.4.20

[Revisión b7ed3be](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/b7ed3be)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51954287787)
· [Explorar las mediciones](Arranque.html)

**Decisión para 0.4.21.** Abrir la base al crear el servicio. La mediana
en frío empeoró en ambas series al solicitar la apertura mientras se
construía la interfaz. El p95 mejoró en la segunda serie y empeoró en la
primera. La apertura anticipada sigue disponible para comparar en la
variante de medición.

## Tiempo hasta poder escribir

Dos series de [120](startup.json) y [120 aperturas](startup-repeat.json)
de la misma APK de medición. Android 15 x86_64 emulado, una sola terminal,
sin red. El reloj acaba en la entrega de un cuadro con prompt y foco.
Cada regreso comprueba la misma actividad, el proceso de la aplicación,
la shell y una variable. Se exigió la ejecución de una orden en todos
los casos. Los arranques en frío parten de datos vacíos. El ensayo no
mide cuánto tarda en migrar una base existente.

Cada celda indica mediana y p95 en milisegundos. Hay 30 muestras por
celda en cada serie. La fila conjunta se calculó sobre las 60 muestras
individuales por combinación, sin promediar percentiles.

| Serie | Frío · servicio | Frío · anticipada | Regreso · servicio | Regreso · anticipada |
|---|---:|---:|---:|---:|
| Primera | 604,36 / 721,50 | 616,22 / 762,92 | 96,39 / 120,14 | 93,73 / 117,58 |
| Segunda | 601,73 / 671,11 | 614,94 / 653,82 | 96,44 / 129,78 | 99,82 / 123,75 |
| Conjunto | 601,73 / 718,95 | 615,32 / 664,65 | 96,39 / 120,14 | 99,09 / 117,72 |

La apertura anticipada terminó antes de crear el servicio en 21 de los
60 arranques en frío. La mediana desde la creación del servicio hasta
entregar las pestañas pasó de 389,31 a 392,48 ms. Este intervalo mezcla
tiempo de trabajo y espera para entregar el resultado. Los p95 en frío
superaron los 500 ms en ambos modos. Al volver quedaron por debajo de 150 ms.

## Teclado, reposo y recuperación

La [medición de 32 muestras por serie](latency-benchmark.json) registró
un p95 de 22,67 ms para el eco con caché y de 24,86 ms para el cambio de
pestaña con reutilización. Se alcanzó el presupuesto de cambio de pestaña.
El eco superó los 16 ms previstos. La mediana hasta preparar el cuadro
en la shell fue de 0,60 ms. La espera hasta predibujo fue de 9,04 ms
y de predibujo a entrega de 5,98 ms. Los cuantiles de las etapas no
se suman para calcular el total.

En diez minutos de reposo con depuración, los dos emuladores quedaron
por debajo de 60 MiB de PSS y 1 % de CPU sobre un núcleo. Se tomaron
21 muestras en [Android 10](idle-29.json) y [Android 15](idle-35.json).
La actualización de código 13 a 29 pasó en [API 29](upgrade-29.txt) y
[API 35](upgrade-35.txt). Se recuperó la disposición anterior después
de simular una versión de esquema incompatible. La [actualización
del piloto](pilot-installation.txt) usa una base adaptada y certificados
temporales. Estas pruebas siguen pendientes en Android ARM64 físico.

## Reproducir los cálculos

Desde la raíz del repositorio ejecuta `python3 docs/b7ed3be/arranque.py`
con Python 3.11 o posterior. El programa valida las muestras y regenera
el informe interactivo. Consulta el [protocolo](../PERFORMANCE.md)
para comprobar también las huellas contra los instaladores del ensayo.
