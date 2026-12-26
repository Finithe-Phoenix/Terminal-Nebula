# Nebula 0.4.13-scroll · Desplazamiento del historial

[Revisión 69ce3af](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/69ce3af)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51912030103)
· [Protocolo](../PERFORMANCE.md) · [Piloto anterior](../341ca9f/README.md)

El [piloto de depuración](debug.txt) tiene código de versión 22 y SHA-256
`b12c652dc12c8e201cae0c9eb519bc0f3091914b158a46c279aea418e2861cd8`.
Contiene los mismos 102 binarios nativos para ARM64 y x86_64 que la
[variante de medición](benchmark.txt). Las pruebas de Android usaron
emuladores x86_64. Antes de sustituir el piloto, comprueba tu
[copia externa](../BACKUPS.md). La firma de prueba puede variar.

## Qué cambia al leer una salida larga

Los grupos de texto se desplazan con las líneas del historial. El motor
verifica el contenido y el estilo de cada grupo antes de reutilizarlo.
En seis posiciones, incluidas la transición a texto antiguo y una fila
a más de 90 000 posiciones del final, Android registró **18 segmentos**
con la caché nueva frente a **178** al volver a dibujar todo. Las seis
capturas coincidieron píxel por píxel en cada variante.

## Prueba continua en Android 15 a 60 Hz

Tras imprimir 100 000 números con `seq`, cada modalidad recorrió 64 filas
en cada sentido entre los desplazamientos 1 968 y 2 032. Se pidió una
fila por llamada de animación. Se comparó la caché fija por posición
de pantalla con la caché que sigue las filas. El orden fue ABBA.
Se usó la misma cuadrícula de 29 × 146 celdas dentro de cada ensayo.

| APK y caché | Posiciones agrupadas de 128 | Cuadros fuera de plazo | Mediana, ms | p95, ms |
|---|---:|---:|---:|---:|
| Medición, fija | 1 | 4 / 127 | 17,26 | 41,43 |
| Medición, por historial | 0 | 5 / 128 | 18,51 | 25,79 |
| Depuración, fija | 9 | 13 / 119 | 25,87 | 44,46 |
| Depuración, por historial | 8 | 12 / 117 | 24,16 | 39,11 |

En ambas variantes se redujo el p95. En la APK de medición aumentaron
la mediana y el número de cuadros fuera del plazo que asigna Android.
Se estimaron dos intervalos de refresco sin llamada de animación con
la caché fija y cinco con la nueva. En depuración se estimaron cero
en ambos casos. Android no indicó pérdidas de informes de métricas.

Las posiciones agrupadas se cuentan en el predibujo. Los tiempos de los
cuadros proceden de `FrameMetrics` para la ventana completa. Las llamadas
de animación son un tercer contador independiente. Ninguno permite
afirmar que todos los cuadros se presentaron en un panel físico.
La carga de cada emulador varía. Sigue pendiente repetir el ensayo en
[hardware ARM64](../PRUEBA-ARM64.md) a 60 Hz y a 120 Hz cuando sea posible.

- Medición sin depuración — [Muestras](performance-benchmark.txt) y [análisis](latency-benchmark.json).
- Piloto de depuración — [Muestras](performance-debug.txt), [análisis](latency-debug.json) y [lectura de ADB](collector-smoke.json).

Se reprodujeron los dos análisis a partir de los registros de Actions,
verificando la revisión y el SHA-256 de la APK correspondiente.

## Teclado y pestañas

En la variante de medición con caché el p95 del eco fue de 23,23 ms,
todavía por encima de 16 ms. El cambio de pestaña dio 36,76 ms en la
serie de dibujo. La serie independiente de la ventana arrojó 41,58 ms
al conservar sus indicadores y 34,25 ms al volver a aplicarlos. El
resultado de esta última comparación cambió de sentido respecto al
[piloto anterior](../341ca9f/README.md). Hace falta repetirla en un
entorno estable para determinar el efecto sobre la latencia.

## Sesiones y recuperación

En [Android 10](twenty-29.txt) y [Android 15](twenty-35.txt) las veinte
shells conservaron PID y variables al desconectar y volver tras un aviso
simulado de memoria. Tras detener la aplicación, se recuperaron las veinte
carpetas en procesos nuevos sin repetir comandos, tanto en
[Android 10](restore-29.txt) como en [Android 15](restore-35.txt).

En la prueba separada de búsqueda se conservaron el resaltado y la
posición del historial extenso. La reconexión mantuvo el PID original.
Registros y capturas de [Android 10](history-29.txt) ([imagen](match-29.png))
y [Android 15](history-35.txt) ([imagen](match-35.png)).

## Comandos de Linux y trabajo en equipo

La [prueba con Git y Python](offline.txt) ejecutó un script guardado con
el editor integrado, registró el cambio y recuperó la versión del commit.
Se exportó el repositorio a Linux, donde se verificó el archivo y se
comprobó la integridad del repositorio. También se probaron la entrada y
la privacidad en [teléfono](input-phone.txt) y [tableta](input-tablet.txt).

![Comandos locales y resultado de una tarea](development.png)

La [prueba de cuatro paneles](panels.txt) mantuvo los cuatro PID al rotar,
recuperó la cuadrícula al reconectar y conservó la distribución al restaurar
en procesos nuevos. La tarea oculta terminó con su PID original.

![Cuatro terminales con procesos independientes](panels.png)

En [Android 10](ssh-29.txt) y [Android 15](ssh-35.txt) se transfirió un
archivo de 1 049 600 bytes por SFTP y se comparó la descarga byte a byte.
Se rechazó el cambio de identidad del servidor. En Android 15, ADB perdió
la conexión en el primer intento antes del envío. El trabajo de SSH se
repitió con la misma APK y pasó la prueba completa.

## Inicio

Se comprobaron los [120 lanzamientos](startup.json) de la variante de
medición, incluidos el PID y la variable en cada reconexión. Con verificación
anticipada, las 30 aperturas en frío tuvieron una mediana de 515,36 ms y un
p95 de 1 039,03 ms. Los 30 retornos dieron 87,17 y 196,39 ms respectivamente.
Ambos p95 superaron los objetivos. La variación entre ejecuciones requiere
una referencia estable en ARM64. H18 permanece abierto.
