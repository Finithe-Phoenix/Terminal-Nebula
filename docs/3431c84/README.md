# Nebula 0.4.21 · Conservación de datos y arranque

[Revisión 3431c84](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/3431c84)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51957883247)
· [Informe interactivo](Arranque.html)

Android 10 o posterior, arm64-v8a y x86_64. La APK de depuración
tiene una [firma temporal](signing.txt) distinta de la distribuida con
0.4.19. Utiliza un equipo de pruebas limpio. Conserva tu instalación
anterior y verifica una [copia externa](../BACKUPS.md) antes de cualquier
migración. Para el uso continuado por un equipo, consulta la [guía del
canal privado](../PILOT.md).

## Pestañas e historial

Se sustituyó el manejador predeterminado de corrupción de SQLite para
la disposición y el registro de comandos. Al detectar corrupción se
interrumpe la operación. La prueba crea dos bases aisladas, comprueba
los registros y altera sus cabeceras. Tras intentar leer y escribir en
cada base, exige que conserve todos los bytes dañados. Solo la prueba
vuelve a colocar la imagen conocida y comprueba la lectura original.
La aplicación no repara una base dañada automáticamente.

Se repitió la comprobación en la prueba de veinte terminales de
[Android 10](twenty-29.txt) y [Android 15](twenty-35.txt), durante la
[restauración en API 29](restore-29.txt) y [API 35](restore-35.txt) y
al probar [100 000 líneas en API 29](history-29.txt) y [API 35](history-35.txt).
Las veinte sesiones se reconectaron en vivo con sus PID y variables.
La recuperación después de una detención forzada abrió veinte shells
nuevas en sus carpetas sin repetir órdenes. Se mantuvieron el título
y la selección. La [prueba de tableta](panels.txt) verificó cuatro
paneles y cuatro destinos de teclado en ventana flotante.

Al actualizar una base de código 13 a código 30 con el mismo certificado
temporal se conservaron los datos de [API 29](upgrade-29.txt) y
[API 35](upgrade-35.txt). Una versión de esquema incompatible activó el
modo temporal y se conservó la disposición previa. El [canal de equipo](pilot-installation.txt)
se probó con una base 13 adaptada a su identificador. La actualización
con el certificado permanente del equipo queda pendiente.

## Tiempos

El [ensayo de arranque](startup.json) incluye 120 aperturas en una única
APK de medición en Android 15 x86_64 emulado. Hay 30 observaciones por
celda. Cada celda muestra la mediana y el p95 en milisegundos.

| Momento de apertura de SQLite | Frío | Regreso |
|---|---:|---:|
| Inicio del servicio, usado en 0.4.21 | 641,11 / 749,98 | 104,19 / 125,30 |
| Anticipada, alternativa experimental | 628,66 / 1182,81 | 104,90 / 134,25 |

En la configuración usada por el piloto la mediana desde la creación
del servicio hasta finalizar la lectura fue de 66,34 ms. Desde el final
de la lectura hasta recibir los datos en la interfaz fue de 299,17 ms.
Aún hace falta identificar qué trabajo bloquea el hilo principal. El
p95 en frío superó el objetivo de 500 ms. Al volver quedó por debajo
de 150 ms. Las [dos series anteriores](../b7ed3be/README.md) se mantienen
separadas porque usaron otra APK y otro protocolo.

En la [prueba de teclado](latency-benchmark.json) de 32 muestras por serie
la mediana y el p95 del eco con caché fueron 18,04 y 50,69 ms. La mediana
hasta preparar el cuadro fue de 0,62 ms. El cambio de pestaña con
reutilización tardó 33,88 y 46,19 ms. El eco superó el objetivo de
16 ms y el cambio quedó dentro de 50 ms. La [prueba en reposo de API 29](idle-29.json)
y la de [API 35](idle-35.json) registraron 21 muestras cada una en
diez minutos con depuración. Se mantuvieron por debajo de 60 MiB de
PSS y 1 % de CPU sobre un núcleo. Estos datos no miden la batería.

## Verificación y límites

Se comprobaron las huellas de los [artefactos de Actions](actions.json)
y de los [seis instaladores](builds.json). Las dos compilaciones de
piloto y las dos de entrega coincidieron dentro de cada canal antes
de firmar. Los 102 archivos nativos y 540 recursos coincidieron entre
las seis APK. Se verificó la firma de la APK de depuración. Los
[22 trabajos](ci.json) pasaron después de repetir el de teléfono Android
10 por una [caída de PackageManager](system-api29-attempt1.txt) con un
límite de crecimiento de 16 MiB. La [repetición](package-install.txt)
rechazó el instalador dañado y conservó el original.

La [CLI nativa de Linux ARM64](native.txt) pasó las pruebas con PTY,
Git, Python y SQLite. En Linux x86_64 también se ejecutó el
[diagnóstico local](linux-local.jsonl). Quedan pendientes Android ARM64
físico en teléfono y tableta, pruebas de ocho horas, medición de energía,
firma estable y prueba integral de 1.0.

Desde la raíz del paquete extraído usa Python 3.11 o posterior para
recalcular el informe con los [protocolos](../PERFORMANCE.md).

~~~sh
sha256sum -c SHA256SUMS
python3 docs/3431c84/arranque.py
python3 android/tools/check-doctor.py docs/3431c84/linux-local.jsonl --mode quick --os linux --arch x86_64
~~~
