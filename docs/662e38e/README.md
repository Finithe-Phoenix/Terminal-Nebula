# Nebula 0.4.9-startup · Piloto de apertura de terminales

[Revisión 662e38e](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/662e38e)
· [GitHub Actions, 14 trabajos correctos](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51901553080)
· [Protocolo](../PERFORMANCE.md)

El instalador del piloto es la APK de depuración, código de versión 18,
SHA-256 `b7ad0f2fc835b3a0b497f715b3b8092d56ac68e5ada2da887f7b47eb6b7e7d2d`.
Usa datos de prueba y prepara una [copia externa](../BACKUPS.md) antes
de cambiar de piloto. La firma de depuración puede cambiar entre ejecuciones.

La APK del ensayo de apertura tiene la depuración desactivada y SHA-256
`b6b3c583997da4e92d17439e951c494d60522f019af45b780568a825f6ce9cb5`.
Se comprobaron las [bibliotecas del piloto](debug.txt) y las de la
[variante de medición](benchmark.txt). Sus 102 archivos nativos son idénticos.
El observador de tiempos queda fuera del piloto. Ambas variantes incluyen
ARM64 y x86_64. Las mediciones proceden de emuladores x86_64.

## Tiempos de apertura en Android 15

Se hicieron dos series de 120 aperturas con la misma lógica de la aplicación.
Ambas comparan el inicio anticipado de la verificación de Git y Python con
la verificación al preparar la primera shell. En 120 parejas se recuperaron
la misma actividad, el proceso de Nebula, el PID de la shell y una variable
local tras volver desde otra aplicación.

| Escenario | Mediana serie 2, ms | p95 serie 2, ms | Mediana de ambas series, ms | p95 de ambas series, ms |
|---|---:|---:|---:|---:|
| Frío de referencia | 756,05 | 915,18 | 734,48 | 1 062,76 |
| Frío con verificación anticipada | 686,40 | 1 633,66 | 671,58 | 1 197,00 |
| Regreso de referencia | 102,02 | 138,92 | 101,60 | 141,81 |
| Regreso con verificación anticipada | 103,40 | 213,03 | 103,13 | 193,69 |

Datos por apertura de la [primera serie](../5764d0a/startup.json) y
[segunda serie](startup.json). Para cada fila se ordenaron las 60
observaciones originales y se tomó la posición 57 para el percentil 95.

La mediana en frío mejoró un 8,6 %. El p95 combinado empeoró en ambos
escenarios. Las 60 aperturas en frío del piloto tardaron al menos 500 ms
y cinco regresos tardaron al menos 150 ms. El regreso no repite la lectura
de herramientas. Se necesita separar la variabilidad del emulador de los
costes de la app antes de extrapolar a dispositivos físicos. H18 sigue abierto.

## Dibujo y continuidad

En el [ensayo con teclado oculto](performance.txt) se comprobó que el mismo
cuadro en una cuadrícula estable produjera píxeles idénticos con y sin caché.
Con caché, el p95 de la entrada fue de 23,66 ms y el de cambio de pestaña
de 45,40 ms frente a objetivos de 16 y 50 ms. La [lectura breve por ADB](collector-smoke.json)
verifica la captura de contadores. Falta medir el consumo sostenido.

El historial de 100 000 líneas pasó en [Android 10](history-29.txt) y
[Android 15](history-35.txt) tras repetir el trabajo afectado por el
bloqueo de Pixel Launcher en el segundo sistema. Se verificaron la búsqueda,
el desplazamiento de 500 filas y la reconexión con el mismo PID.

| Android 10 | Android 15 |
|---|---|
| ![Marca inicial en API 29](match-29.png) | ![Marca inicial en API 35](match-35.png) |

La siguiente validación requiere [hardware ARM64](../PRUEBA-ARM64.md).
