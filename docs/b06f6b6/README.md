# Nebula 0.4.11-memory · Memoria con veinte sesiones

[Revisión b06f6b6](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/b06f6b6)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51907492212)
· [Protocolo](../PERFORMANCE.md) · [Piloto anterior](../8ab94aa/README.md)

APK de depuración de uso interno, código de versión 20. SHA-256
`aed2d71e2972b9b82aa240b0c015dcc9f16c24c747e332b8fd9d5b7735d91111`.
La [APK interactiva](debug.txt) y la [variante de medición](benchmark.txt)
contienen los mismos 102 binarios nativos entre ARM64 y x86_64. Todas
las pruebas Android de esta revisión se ejecutaron en emuladores x86_64.
Antes de cambiar de piloto comprueba tu [copia externa](../BACKUPS.md).
La firma de depuración puede cambiar.

## Veinte terminales locales

En cada una de las veinte shells se estableció una variable distinta y se
imprimieron 1 000 números con `seq`. Las consultas sin coincidencia dejaron
las veinte vistas intactas. Cada pestaña encontró su marca propia, regresó
al final y recorrió diez tramos de 50 filas. La prueba llamó a
`onTrimMemory(TRIM_MEMORY_BACKGROUND)` en el servicio real de Nebula.
Cada hilo de la terminal compactó sus filas ocultas y mantuvo el cuadro
en pantalla. La prueba simuló el aviso, sin agotar la RAM del emulador.

| Una ejecución por sistema | Android 10 | Android 15 |
|---|---:|---:|
| PSS con una shell, KiB | 35 966 | 48 676 |
| PSS tras recibir la salida de las veinte, KiB | 44 897 | 58 066 |
| PSS antes del aviso, KiB | 60 995 | 96 160 |
| PSS después del aviso, KiB | 60 963 | 62 216 |
| Reducción de capacidad de los búferes Rust, bytes | 14 502 048 | 22 391 296 |
| Cambio de la memoria nativa asignada al proceso, bytes | −14 809 664 | −34 283 056 |
| Evidencia | [Sesiones](twenty-29.txt) · [Recuperación](restore-29.txt) | [Sesiones](twenty-35.txt) · [Recuperación](restore-35.txt) |

El PSS es la memoria residente proporcional de la aplicación con la
instrumentación, sin contar los procesos hijos. Disminuyó 32 KiB en
Android 10 y 33 944 KiB en Android 15. El asignador y otros componentes
del proceso afectan a las lecturas. El ahorro en un dispositivo concreto
puede variar. En el [ensayo de Linux](../trim-linux.txt) el PSS apenas cambió.

Después de compactar, las veinte terminales conservaron su desplazamiento,
volvieron a la última línea y aceptaron órdenes con la interfaz desconectada.
Tras volver, coincidieron los veinte PID y sus variables. La detención
forzada y la restauración manual abrieron veinte shells nuevas en sus
carpetas, con la selección y el título guardados y cero órdenes repetidas.

![Selector con las veinte pestañas abiertas](switcher-35.png)

## Una sesión con 100 000 números

En la prueba separada de salida extensa, el aviso llegó con el resultado
inicial resaltado en pantalla. Se conservaron la consulta y la posición.

| Indicador | Android 10 | Android 15 |
|---|---:|---:|
| Desplazamiento hasta el resultado | 99 972 | 99 974 |
| Capacidad recuperada, bytes | 271 385 | 271 382 |
| PSS antes y después, KiB | 39 673 → 39 023 | 49 091 → 49 111 |
| Evidencia | [Registro](history-29.txt) · [Captura](match-29.png) | [Registro](history-35.txt) · [Captura](match-35.png) |

En ambos casos se avanzó 500 filas, se desconectó la interfaz y se volvió
a la misma posición. Al regresar a la salida en vivo el PID coincidió.

## Dibujo y entrada

La [prueba de Android 15](performance.txt) confirmó píxeles iguales en
29 × 146 celdas. Se tomaron 32 muestras por acción y modo. Las columnas
indican el percentil 95 en milisegundos de cada intervalo por separado.

| Acción | Hasta el predibujo | Predibujo al envío | Total |
|---|---:|---:|---:|
| Eco directo | 28,76 | 18,17 | 40,62 |
| Eco con caché | 24,24 | 21,76 | 38,14 |
| Cambio directo | 20,83 | 52,07 | 74,14 |
| Cambio con caché | 23,27 | 38,39 | 49,21 |

Con la caché, el eco registró 32 segmentos en vez de 992 en total. El
cambio quedó por debajo de 50 ms. La entrada sigue por encima de 16 ms.
Falta medir la presentación en pantalla y el consumo en ARM64 real.
La [lectura de ADB](collector-smoke.json) solo valida el acceso a contadores.

## Desarrollo local y transferencia a Linux

El [teléfono con Android 10](offline-29.txt), el [teléfono con Android 15](offline-35.txt)
y la [tableta con Android 15](offline-tablet.txt) ejecutaron las mismas órdenes
en la shell de la APK. En cada uno, se escribió un programa con `neb edit`,
se ejecutó con Python 3.14.11, se pasó su salida por `tr` y se registró
el archivo con Git 2.56.1. Se leyó la versión del commit mediante una tubería
a Python. Linux clonó el paquete de Git exportado, ejecutó `git fsck --full`
y comprobó que el archivo era idéntico. La [prueba del instalador](package-install.txt)
en Android 10 confirmó la integridad del original tras rechazar una APK alterada.

![Prueba y commit locales desde la terminal de la tableta emulada](git-local.png)

## Aperturas y reconexión

Se verificaron los [120 lanzamientos](startup.json) de la APK de medición
con 30 muestras por modo y estado. Cada reconexión comprobó el PID y la
variable de la shell. Con la verificación anticipada de los ejecutables,
la mediana y el percentil 95 fueron 486,61 y 563,34 ms en frío, y 99,79
y 111,91 ms al volver. El arranque en frío supera el presupuesto de
500 ms para el p95. H18 sigue pendiente de [pruebas físicas](../PRUEBA-ARM64.md).
