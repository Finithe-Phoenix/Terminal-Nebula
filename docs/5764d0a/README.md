# H18 · Primer ensayo de apertura en Android 15

[Revisión 5764d0a](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/5764d0a) · [Trabajo de arranque](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51899945046/job/160462975559) · [Datos originales](startup.json) · [Protocolo](../PERFORMANCE.md)

La APK de medición 0.4.9-startup se ejecutó sin depurador en Android 15
emulado, x86_64. SHA-256 de esa APK
`d72e4bed3ebaf243276f529b2df379dfe820ac431ae31f6c9675656c532346f0`.
Se comprobaron las [bibliotecas de ambas arquitecturas](benchmark.txt).
La prueba de arranque validó las 120 aperturas. En cada una de las 60
parejas, la app y la shell conservaron sus respectivos PID y la variable
de la prueba al volver. Se exigió que la actividad hubiera pasado por
`onStop` y que se reutilizara la misma instancia.

| Apertura hasta el cuadro con foco y prompt | n | Mediana, ms | p95, ms |
|---|---:|---:|---:|
| Fría, verificación al abrir la shell | 30 | 726,35 | 1 568,65 |
| Fría, verificación anticipada | 30 | 650,69 | 1 197,00 |
| Regreso, verificación original | 30 | 101,01 | 141,96 |
| Regreso, verificación anticipada | 30 | 101,74 | 193,69 |

La mediana en frío se redujo 75,67 ms, un 10,4 %. El regreso a la sesión
viva no vuelve a leer las bibliotecas en ninguno de los dos modos. Las
medianas de regreso difieren en menos de 1 ms y el p95 varió 51,73 ms.
Con 30 muestras, el p95 corresponde a la segunda medición más lenta.
Una sola serie en un ejecutor compartido no permite atribuir la variación
a la preparación de las herramientas. Las dos cifras p95 del piloto
superan los objetivos de 500 y 150 ms. H18 permanece abierto.

## Control del ensayo visual separado

En esta revisión, el [trabajo de dibujo](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51899945046/job/160462975581)
detectó diferencias de píxeles. El registro del emulador mostró eventos
de apertura del teclado durante el ensayo. Faltan las dos capturas de
esa ejecución para identificar la causa. La prueba revisada exige un
intervalo estable con el teclado oculto, comprueba la misma pantalla de
terminal y guarda las dos capturas si no coinciden. La comparación sigue
siendo exacta. Este incidente se mantiene en seguimiento para H19.
