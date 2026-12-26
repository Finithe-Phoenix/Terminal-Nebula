# Nebula 0.4.10-search · Búsquedas con menos memoria

[Revisión 8ab94aa](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/8ab94aa)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51904396183)
· [Método y resultados de Linux](../search-linux/README.md)

La APK de depuración tiene código de versión 19 y SHA-256
`f27457c459e831759bc44e2fa4a71afaf64d06e979b768761828202a06eba866`.
La [variante de uso interactivo](debug.txt) y la [de medición](benchmark.txt)
incluyen los mismos 102 archivos nativos para ARM64 y x86_64. Se usaron
emuladores x86_64. La prueba física sigue [pendiente](../PRUEBA-ARM64.md).
Usa datos de prueba y verifica una [copia externa](../BACKUPS.md) antes
de cambiar de piloto. La firma de depuración puede cambiar.

## Historial de una shell local

El buscador deja intacta la vista hasta encontrar una coincidencia.
Con **Ctrl + Mayús + G** o **⋮ → Buscar en salida** se puede consultar
la salida de la sesión viva. El [límite en memoria](../EMULATION.md)
depende de los bytes de las filas antiguas. La búsqueda está desactivada
en pestañas privadas, SSH y durante el uso de la pantalla alternativa.

| Una sesión con 100 000 números | Android 10 | Android 15 |
|---|---:|---:|
| PSS tras recibir la salida, KiB | 42 251 | 49 166 |
| PSS con el resultado, KiB | 44 982 | 51 879 |
| Incremento, KiB | 2 731 | 2 713 |
| Incremento en 0.4.9, KiB | 6 676 | 18 421 |
| Desplazamiento hasta la marca inicial | 99 972 | 99 974 |
| Evidencia | [Registro](history-29.txt) · [Captura](match-29.png) | [Registro](history-35.txt) · [Captura](match-35.png) |

Los dos emuladores avanzaron 500 filas, desconectaron la interfaz, volvieron
a la misma posición y comprobaron el PID al regresar al final. Cada cifra
procede de una sola lectura por fase y versión, incluyendo el diálogo y la
instrumentación. El PSS mide memoria residente proporcional del proceso,
sin sumar los hijos. La comparación entre ejecuciones es orientativa.
Datos anteriores de [Android 10](../662e38e/history-29.txt) y [Android 15](../662e38e/history-35.txt).

## Veinte shells independientes

| Prueba con 1 000 números por pestaña | Android 10 | Android 15 |
|---|---:|---:|
| PSS antes de buscar, KiB | 50 741 | 58 583 |
| PSS tras 20 consultas sin coincidencias, KiB | 50 801 | 58 595 |
| PSS tras encontrar 20 marcas propias, KiB | 54 047 | 62 471 |
| Salida y estado | [Sesiones](twenty-29.txt) · [Recuperación](restore-29.txt) | [Sesiones](twenty-35.txt) · [Recuperación](restore-35.txt) |

Cada consulta sin coincidencias conservó el cuadro previo. Cada sesión
encontró su marca y volvió a la salida en vivo. Al reconectar se conservaron
los veinte PID y las variables. Tras detener el proceso se restauraron las
veinte carpetas en shells nuevas sin repetir los comandos.

## Entrada y cambio de pestaña

La [prueba de dibujo](performance.txt) de Android 15 comparó el mismo cuadro
con y sin caché en 29 × 146 celdas. Los píxeles coincidieron. Se tomaron
32 muestras por acción y modo. Las tres columnas son percentiles 95
calculados por separado, por lo que no se suman.

| Acción | Hasta el predibujo, ms | Predibujo al envío, ms | Total, ms |
|---|---:|---:|---:|
| Eco directo | 12,57 | 13,77 | 23,94 |
| Eco con caché | 15,62 | 17,95 | 31,78 |
| Cambio directo | 21,04 | 27,23 | 45,48 |
| Cambio con caché | 20,64 | 38,57 | 47,68 |

En esta ejecución el p95 con caché superó al directo. La entrada sigue por
encima del objetivo de 16 ms. El cambio de pestaña quedó por debajo de
50 ms en ambos modos. El predibujo incluye la espera del siguiente cuadro.
Falta medir cuándo se presenta el resultado en una pantalla física.

## Apertura

Los [120 lanzamientos sin depurador](startup.json) verificaron el PID de
la shell y una variable en cada retorno. En el modo con verificación
anticipada, las 30 aperturas en frío dieron una mediana de 563,63 ms y un
p95 de 683,53 ms. Los 30 regresos dieron 100,44 y 117,82 ms. La variación
frente al [piloto anterior](../662e38e/README.md) impide extrapolar estos
resultados a hardware ARM64. La [lectura por ADB](collector-smoke.json)
solo comprueba el acceso a contadores. H18 permanece abierto.
