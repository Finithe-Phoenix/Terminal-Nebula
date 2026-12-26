# Nebula 0.4.22 · Primera orden y continuidad entre terminales

[Revisión 94b9d62](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/94b9d62)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51961811161)
· [Informe interactivo](Arranque.html)

La APK de depuración requiere Android 10 o posterior, ARM64 o x86_64.
Su [certificado temporal](signing.txt) difiere del de 0.4.21. Pruébala en una
instalación limpia y conserva la anterior. Desinstalar borra los datos
privados. Revisa las [copias](../BACKUPS.md) antes de migrar. Para la
distribución interna sigue la [guía del piloto](../PILOT.md).

## Trabajar desde dos terminales

El ejercicio adicional [equipo.sh](equipo.sh) crea un proyecto Git local,
una base SQLite con Python y tres tareas en un espacio de prueba propio.
En una terminal normal, con las herramientas de desarrollo disponibles,
guarda el script revisado en HOME. En Android puedes importarlo desde
[Archivos](../FILES.md). Evita las pestañas privadas, que rechazan las
tareas guardadas. Ejecuta el primer comando en una pestaña y el segundo
en otra, una vez que aparezca PREPARADO.

~~~sh
sh "$HOME/equipo.sh" preparar
sh "$HOME/equipo.sh" revisar
~~~

La segunda terminal debe mostrar `EQUIPO OK` al comprobar Git, la base, la
marca de una sola línea y los códigos 0, 0 y 17. Se conserva la carpeta
`~/nebula-lab-0422`. La preparación rechaza una carpeta existente.
La [prueba de la CLI de Actions en Linux x86_64](equipo.txt) se realizó
desde procesos de shell independientes, también con espacios y acentos en
la ruta. Se conservaron las tareas previas y se detectó la marca duplicada.
Se validó el [diagnóstico rápido](linux-local.jsonl). Este ejercicio
adicional está pendiente en Android.

Los emuladores de [Android 10](offline-29.txt) y [Android 15](offline-35.txt)
probaron por separado la shell nativa, comandos con tuberías, el editor,
Python con SQLite, un commit Git y un bundle clonado y verificado en Linux.
La [prueba de Linux ARM64](native.txt) cubrió 100 reconexiones a la misma
shell, cuatro PTY con redimensión y 500 tareas con diez clientes concurrentes.

## Cuánto tarda en aceptar una orden

La variante de medición usó una sola vista y abrió SQLite al comenzar el
servicio. Se retiró la apertura anticipada tras los resultados de
[0.4.20](../b7ed3be/README.md) y [0.4.21](../3431c84/README.md).
El [registro de 120 aperturas](startup.json) en Android 15 x86_64 emulado
incluye 30 observaciones por celda. Cada celda muestra mediana y p95 en ms
hasta el cuadro con prompt y foco de teclado.

| Estado del primer inicio de cada pareja | Frío | Regreso a la misma shell |
|---|---:|---:|
| Sin datos | 501,73 / 568,41 | 87,95 / 118,41 |
| Una pestaña finalizada y un archivo en HOME | 501,54 / 599,16 | 85,81 / 105,81 |

En los 30 bloques se validó el PID y la variable de cada shell al volver.
Tras `exit 17` y la detención del proceso se exigieron PID nuevos, la
lectura del resultado guardado y el contenido del archivo anterior. Cada
inicio con datos siguió al inicio vacío del mismo bloque. Las cachés del
sistema y la inicialización también pueden influir. El p95 cumplió el
objetivo de regreso de 150 ms y superó el de 500 ms en frío.

### Primer dibujo y espera de entrega

| Intervalo en frío | Sin datos | Con datos |
|---|---:|---:|
| Apertura de SQLite, mediana | 29,03 ms | 1,89 ms |
| Inicio del servicio a lectura completa, mediana | 37,48 ms | 9,73 ms |
| Fin de la lectura a entrega en la interfaz, mediana | 254,45 ms | 299,80 ms |
| Primer dibujo a siguiente mensaje, mediana | 296,91 ms | 295,71 ms |
| CPU del hilo principal en ese tramo, mediana | 2,75 ms | 3,38 ms |
| Aperturas con espera y dibujo simultáneos | 25 de 30 | 26 de 30 |
| Porcentaje del tiempo total de espera que coincide con el dibujo | 97,25 % | 95,90 % |

El [protocolo](../PERFORMANCE.md) calcula la intersección de ambos
intervalos para cada muestra y divide su suma por la suma de todas las
esperas. En 58 de los 60 inicios en frío, el aviso de entrega del primer
cuadro y el siguiente mensaje del hilo principal se registraron a menos de
1 ms entre sí. En ninguno se observó el prompt antes del primer dibujo.
El tiempo transcurrido incluye esperas y planificación del sistema.
No identifica un responsable único ni mide la presentación física del
cuadro. Conviene medir la sincronización del hilo principal con el hilo
de dibujo antes de cambiar el renderizado o volver a modificar SQLite.

En la [prueba de teclado](latency-benchmark.json) el eco con caché
registró mediana de 16,95 ms y p95 de 53,53 ms. El cambio de pestaña
con reutilización dio 31,73 y 36,23 ms. El cambio cumplió el objetivo de
50 ms. El eco excedió el de 16 ms.

En reposo, las 21 muestras de diez minutos dieron picos de PSS de
27,99 MiB en [Android 10](idle-29.json) y 38,07 MiB en
[Android 15](idle-35.json). La CPU media de la app fue del 0,067 % y
el 0,065 % de un núcleo respectivamente. Estos ensayos se hicieron
con la variante de depuración y no miden la autonomía de una batería.

## Persistencia y verificación

Las pruebas de [Android 10](twenty-29.txt) y [Android 15](twenty-35.txt)
conservaron 20 sesiones vivas al reconectar. Al interrumpir el proceso
se abrieron 20 shells nuevas en sus carpetas sin repetir comandos en
[API 29](restore-29.txt) y [API 35](restore-35.txt). Estas cuatro pruebas y
las de 100 000 líneas en [API 29](history-29.txt) y [API 35](history-35.txt)
comprobaron también que la app preservara las dos bases dañadas.

Se comprobó la actualización del código 13 al 31 con la misma firma
temporal en [Android 10](upgrade-29.txt) y [Android 15](upgrade-35.txt).
El [piloto](pilot-installation.txt) convivió con el canal de entrega en
Android 15. Android rechazó un certificado diferente. La [prueba de
instalación interrumpida y APK dañada](package-install.txt) en Android 10
conservó el paquete original.

Las [dos compilaciones independientes](builds.json) de cada canal, piloto y
entrega, coincidieron antes de firmar. Los 102 binarios nativos y 540
recursos coincidieron en las seis APK. Se cotejaron las huellas de los
[artefactos](actions.json) y los [trabajos de Actions](ci.json).
Faltan las pruebas de Android ARM64 en teléfono y tableta, las ocho
horas de uso, la medición de energía y temperatura, la firma estable y
la prueba integral de 1.0.

Desde la raíz del laboratorio extraído, con Python 3.11 o posterior,
se puede recalcular el informe y revisar el diagnóstico.

~~~sh
sha256sum -c SHA256SUMS
python3 docs/94b9d62/arranque.py
python3 android/tools/check-doctor.py docs/94b9d62/linux-local.jsonl --mode quick --os linux --arch x86_64
~~~
