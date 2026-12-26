# H18 · Dibujo y cambio de pestaña en Android 15

[APK de la revisión cc5950d](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51886253474) · [Trabajo de rendimiento](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51886253474/job/160418328886) · [Prueba de interfaz](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/cc5950d/android/app/src/androidTest/kotlin/dev/nebula/terminal/PerformanceProbe.kt) · [Muestras](performance.txt)

La prueba de escritura registró 32 segmentos de texto al reutilizar filas,
frente a 992 al dibujar el contenido completo. La captura con PixelCopy
coincidió píxel por píxel para la misma pantalla con texto en color,
negrita y acentos. El ahorro de trabajo en la vista fue del 96,8 % para
esa carga. La latencia cambió en ambos sentidos.

| Acción y modo | Mediana | Percentil 95 | Segmentos registrados en 32 cuadros |
|---|---:|---:|---:|
| Escribir o borrar, dibujo completo | 22,14 ms | 48,53 ms | 992 |
| Escribir o borrar, reutilizando filas | 25,60 ms | 38,36 ms | 32 |
| Cambiar de pestaña, dibujo completo | 39,18 ms | 60,72 ms | 960 |
| Cambiar de pestaña, reutilización habilitada | 31,96 ms | 73,52 ms | 960 |

La escritura bajó 10,17 ms en el percentil 95 y subió 3,47 ms en la
mediana. En el primer cuadro de otra pestaña ambos modos dibujan todo el
contenido. La diferencia de tiempos en ese escenario exige repetir la
prueba en hardware. En esta ejecución se superaron los presupuestos de
16 ms para entrada y 50 ms para cambio de sesión. H18 sigue abierto.

## Método

APK de depuración 0.4.5-render, versión 14, SHA-256
`c1e2506a46b21fdc78cd5ce40d6c43180e03306c487bc6cb62d10bc8ddfe9e22`.
Android [API 35](api.txt), [emulador x86_64 a 1200 × 840 y 160 dpi](display.txt),
cuadrícula de 29 × 146. Se verificó el [contenido de la APK](abis.txt)
para ambas arquitecturas. Falta ejecución en ARM64 físico.

1. Dos shells locales escriben marcadores diferentes. La prueba comprueba
   que la pestaña oculta recibe salida sin preparar los segmentos de texto
   y que muestra el marcador correcto al volver a ella.
2. Se alterna dibujo directo, reutilización, reutilización y dibujo directo
   en el mismo proceso. Cada bloque usa 20 eventos de escritura o borrado
   y 20 cambios con Ctrl + Tab. Se descartan cuatro repeticiones iniciales
   por escenario y bloque. Quedan 32 observaciones por combinación.
3. El reloj comienza al enviar una tecla sintética desde el hilo de la
   interfaz. Antes de dibujar, la prueba exige que la vista enfocada
   tenga el eco o el marcador esperado. El reloj termina en la llamada
   de confirmación de Android al entregar el cuadro a la cola gráfica.
   Quedan fuera la entrada física y la presentación final del panel.
4. El recuento indica cuántos segmentos se volvieron a registrar al
   dibujar los cuadros observados. La GPU todavía debe componer la
   pantalla. Estas cifras no miden directamente tiempo de CPU ni energía.

La memoria proporcional del proceso (PSS) pasó de 47 398 a 44 690 KiB
entre dos lecturas de la prueba. Son lecturas puntuales con dos shells.
El proceso ya había terminado cuando se solicitaron los informes externos
de cuadros y memoria. Las lecturas internas y las muestras de tiempo se
tomaron con la app abierta. La [guía de medición](../PERFORMANCE.md)
describe los ensayos pendientes de reposo y consumo.
