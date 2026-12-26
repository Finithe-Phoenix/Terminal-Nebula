# Nebula 0.4.12-latency · Del teclado a la pantalla

[Revisión 341ca9f](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/341ca9f)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51909749698)
· [Método](../PERFORMANCE.md) · [Piloto anterior](../b06f6b6/README.md)

La APK interactiva de depuración tiene código de versión 21 y SHA-256
`6e5f032e1d61cdd32f947b487f8cd96c5f86651da4135d08a1a9a6d915b426db`.
Se comprobaron los mismos 102 binarios nativos entre ARM64 y x86_64 en el
[piloto](debug.txt) y la [variante de medición](benchmark.txt). Antes de
cambiar de versión, verifica una [copia externa](../BACKUPS.md). La firma
de depuración puede cambiar.

## Cambio de pestaña

Nebula consulta si hay un panel privado visible. Ahora solo pide a Android
modificar la protección de capturas cuando cambia ese estado. La prueba
alternó cuatro bloques de cambios entre dos terminales normales. La
referencia vuelve a aplicar el mismo indicador a la ventana antes de
cambiar de pestaña. Se incluyeron 32 cambios por condición tras descartar
el calentamiento, con idéntico motor de dibujo.

| Android 15 a 60 Hz | Mediana, ms | p95, ms |
|---|---:|---:|
| Medición con actualización redundante | 31,11 | 36,65 |
| Medición con el ajuste nuevo | 25,18 | 35,38 |
| Depuración con actualización redundante | 30,63 | 53,59 |
| Depuración con el ajuste nuevo | 21,22 | 34,28 |

La mediana bajó en las dos pruebas. El p95 de la APK de medición pasó de
36,65 a 35,38 ms. Las variantes se probaron en emuladores x86_64 distintos
con carga variable. La comparación útil es entre las dos condiciones de
una misma variante. Una sola ejecución no garantiza la misma mejora en hardware.

## Eco del teclado

La prueba envía una tecla a la vista. Comprueba que el cuadro contiene el
carácter añadido o borrado antes del dibujo y espera a que Android indique
el envío del cuadro al sistema gráfico. El recorrido excluye la recepción
desde un teclado físico y la presentación efectiva en pantalla.

| Etapa en la variante sin depuración, con caché | Mediana, ms | p95, ms |
|---|---:|---:|
| Tecla hasta preparar el cuadro en el hilo de la PTY | 0,45 | 3,28 |
| Espera del hilo principal | 0,03 | 0,76 |
| Actualización de la interfaz | 0,15 | 1,48 |
| Espera hasta el predibujo | 10,66 | 14,72 |
| Predibujo hasta el aviso de envío | 4,76 | 8,90 |
| **Recorrido completo** | **16,43** | **21,06** |

Cada fila se calcula sobre sus propias muestras. No se suman los percentiles.
En esta prueba la mayor espera mediana tuvo lugar después de actualizar la
interfaz y antes del dibujo. A 60 Hz, el refresco tarda unos 16,67 ms. El
objetivo de 16 ms de p95 sigue abierto. El eco con dibujo directo dio
20,13 ms de p95. La caché redujo de 992 a 32 los segmentos registrados en
32 ecos y conservó los píxeles de la pantalla de referencia. La reducción
del trabajo registrado no garantizó una mejora de la latencia total.

- APK de medición sin depuración — [Muestras](performance-benchmark.txt) y [estadísticas](latency-benchmark.json).
- APK de depuración — [Muestras](performance-debug.txt), [estadísticas](latency-debug.json) y [comprobación del recolector ADB](collector-smoke.json).

Ambos informes se recalcularon desde los tiempos originales y se compararon
con los de CI, incluida la huella de la APK. Se usó una cuadrícula de 29 × 146.
Queda pendiente la [validación ARM64](../PRUEBA-ARM64.md) de H18.

## Continuidad de las terminales

En [Android 10](twenty-29.txt) y [Android 15](twenty-35.txt), veinte shells
conservaron sus PID y variables tras recorrer el historial, recibir un aviso
simulado de memoria y desconectar la interfaz. La restauración tras detener
la aplicación recuperó veinte carpetas en shells nuevas, sin repetir órdenes
en [Android 10](restore-29.txt) ni en [Android 15](restore-35.txt).

La prueba independiente de 100 000 números conservó el resultado de búsqueda
y el PID en ambos emuladores. Se guardaron los registros y las capturas de
[Android 10](history-29.txt) ([imagen](match-29.png)) y
[Android 15](history-35.txt) ([imagen](match-35.png)).

## Privacidad, comandos locales y arranque

En [teléfono](input-phone.txt) y [tableta](input-tablet.txt) con Android 15
se comprobó la bandera de protección al alternar cinco veces entre una
pestaña normal y una privada. Cada tecla llegó al destino correcto.
Un panel privado visible mantuvo la protección al enfocar un panel normal.

La [prueba de desarrollo](offline.txt) editó un script Python y lo ejecutó
desde el disco y desde el commit guardado. Linux clonó el paquete Git
exportado, comprobó su integridad y comparó los bytes del archivo.

![Commit y ejecución en la tableta emulada](git-local.png)

Los [120 lanzamientos](startup.json) comprobaron la identidad de las
sesiones al regresar. Con la verificación anticipada de herramientas,
el p95 de las 30 aperturas en frío fue de 853,63 ms y el de los 30
regresos de 116,46 ms. El p95 en frío supera el objetivo de 500 ms
y fue mayor que en la ejecución anterior. La verificación en serie
dio 599,79 y 133,68 ms respectivamente. Hay que repetir la medición
de arranque en hardware estable antes de elegir la estrategia final.
