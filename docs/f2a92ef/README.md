# Nebula 0.4.24 · Foco del teclado y coste del primer cuadro

[Revisión f2a92ef](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/f2a92ef)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51973023358)
· [Informe interactivo](Arranque.html)

Android 10 o posterior, ARM64 o x86_64. La [firma de depuración](signing.txt)
cambió respecto a 0.4.23. Usa un entorno de pruebas limpio. Conserva la
versión anterior y verifica una [copia externa](../BACKUPS.md) antes de
migrar. Para instalar en el equipo consulta el [canal de piloto](../PILOT.md).

## Evitar entradas tardías al cambiar de panel

Los paneles visibles conservan sus vistas y sus shells. Si se pasaba de
un panel a otro y se volvía enseguida, una conexión anterior del teclado
podía volver a enviar texto al recuperar el foco. Ahora cada salida del
panel invalida esa conexión. Al regresar, la vista solicita una nueva
si aún tiene el foco. Cerrar una conexión también impide reutilizarla.

La [prueba en tableta Android 15 emulada](input-test.txt) hizo cinco
recorridos de ida y vuelta entre un panel normal y otro privado. Intentó
enviar texto, borrados, Intro, eventos de tecla y solicitudes de pegado
desde las conexiones anteriores. Las cinco operaciones se rechazaron
también en una conexión cerrada. Una conexión nueva ejecutó un cálculo
y se verificó la salida 9701 en el panel normal. Se mantuvo la protección
de captura al compartir pantalla con el panel privado. Falta repetir la
[prueba de entrada](../PANELS.md) en hardware con distintos teclados.

## Integración con herramientas de desarrollo

El comando `neb list --json` expone los resultados a los scripts.
El [contrato de la versión 1](../TASKS.md) describe los campos de cada
tarea y cómo tratar una tarea sin resultado, rutas de Linux con bytes
no UTF-8 y órdenes todavía en ejecución. La tabla de `neb list` sigue
disponible. El nombre y la ruta de una tarea pueden ser sensibles.
El informe excluye los comandos y su salida.

El [ejercicio](equipo.sh) guardó un commit en Git, un valor en SQLite
con Python y una marca de una sola escritura. Se comprobaron las
tres carpetas, los tiempos y los códigos 0, 0 y 17 al cambiar de pestaña
en [teléfono](offline-35.txt) y [tableta](offline.txt) con Android 15
y al reiniciar el emulador de [Android 10](offline-29.txt).
Se utilizaron la APK de depuración, la shell del sistema y los binarios
incluidos. El script se ejecutó desde la terminal visible.

En [Linux ARM64](native.txt) y [x86_64](equipo.txt) se comprobó que una
tubería bloqueada con 1 024 tareas mantuviera la lectura inicial y
permitiera guardar otro resultado desde un segundo proceso. Se verificó
el rechazo de tareas privadas y de registros dañados, la representación
de rutas con bytes arbitrarios y la conservación de las tareas previas.
En pruebas separadas se ejecutaron 500 tareas y 170 lecturas con diez
clientes. El [diagnóstico rápido](linux-local.jsonl) usa el binario x86_64.

## Comparación dentro de la misma APK

Se retiró la creación de los fondos que se sustituían de inmediato. Este
cambio se aplica a todas las variantes. El [ensayo](../PERFORMANCE.md)
compara exclusivamente las esquinas de las teclas y las pestañas.
En Android 15 x86_64 emulado y sin red se hicieron [272 aperturas](startup.json)
con una APK de medición. Los dos [intentos anteriores](../3ea34a2/README.md)
se descartaron completos porque algunos informes de Android no tenían la
marca de primer dibujo. La nueva serie fijó de antemano 17 rondas y al
menos 30 primeros dibujos confirmados por grupo. Cada celda del arranque
muestra mediana y p95 en ms para 34 observaciones. Las esquinas
redondeadas son las usadas en el piloto.

| Hasta el prompt con foco | Redondeadas | Rectas |
|---|---:|---:|
| Frío sin datos | 574,61 / 648,87 | 484,32 / 789,69 |
| Regreso sin datos iniciales | 88,93 / 116,95 | 99,97 / 119,25 |
| Frío con datos | 552,54 / 681,87 | 482,41 / 597,08 |
| Regreso con datos | 85,53 / 104,62 | 89,19 / 122,57 |

En frío con datos, la diferencia de p95 al pasar a esquinas rectas fue de
-84,79 ms. El [intervalo exploratorio del 95 %](comparison.json)
va de -234,44 a -19,38 ms.
Un valor negativo indica menor espera con esquinas rectas. La media
de las dos aperturas con esquinas rectas fue menor en
17 de las 17 rondas. El [cálculo](comparar.py)
remuestrea 10 000 veces rondas completas en orden redondeadas, rectas,
rectas y redondeadas dentro de cada ronda. El p95 depende del segundo
valor más alto de solo 34. La estimación es sensible a valores extremos y
a la correlación temporal entre rondas. En frío sin datos, las esquinas rectas
aumentaron el p95 de 648,87 a 789,69 ms. Al volver a la sesión con datos
también aumentó de 104,62 a 122,57 ms. Ante esos resultados dispares se
mantiene el estilo del piloto. Falta una repetición en Android ARM64.

| Primer cuadro en frío con datos | Redondeadas | Rectas |
|---|---:|---:|
| Medida y disposición | 60,41 / 99,03 | 58,02 / 97,92 |
| Dibujo | 2,32 / 5,79 | 2,32 / 7,96 |
| Sincronización | 0,46 / 8,89 | 0,30 / 4,12 |
| Órdenes gráficas | 158,52 / 188,92 | 88,67 / 104,76 |
| Intercambio de búferes | 135,52 / 152,97 | 137,15 / 159,08 |
| GPU | 138,61 / 156,75 | 137,12 / 160,99 |
| Total del cuadro | 363,91 / 416,82 | 282,56 / 362,16 |

En frío con datos, Android marcó 33 de 34 primeros
dibujos con esquinas redondeadas y 34 de 34 con
esquinas rectas. Sin datos las cifras fueron
34 y 33
respectivamente. Se excluyen los informes sin marca solo de las fases de
FrameMetrics. Los tiempos hasta el prompt incluyen todos los arranques. Las fases pueden
solaparse y la emulación no mide la presentación física en la pantalla.
El foco de la ventana registró 518,05 / 623,61 ms con esquinas
redondeadas y 439,27 / 536,32 ms con esquinas rectas.

En la [prueba de teclado](latency-benchmark.json)
se midieron 16,45 / 26,60 ms en el eco y 22,71 / 32,28 ms
en el cambio de pestaña. Los objetivos de p95 son inferiores a 500 ms
en frío, 150 ms al volver, 16 ms para el eco y 50 ms para cambiar de pestaña.

En los diez minutos en reposo de la variante depurable, los picos de PSS
fueron 30,87 MiB en [Android 10](idle-29.json)
y 40,62 MiB en [Android 15](idle-35.json).
La CPU media de la app fue de 0,06 % y
0,09 % de un núcleo, respectivamente.

## Persistencia y distribución

En [Android 10](twenty-29.txt) y [Android 15](twenty-35.txt) se
reconectaron 20 shells vivas. Tras una interrupción se restauraron
20 carpetas en procesos nuevos sin repetir comandos en
[API 29](restore-29.txt) y [API 35](restore-35.txt). Las pruebas
independientes de 100 000 líneas pasaron en [API 29](history-29.txt) y
[API 35](history-35.txt). Estas seis pruebas verificaron que se preservaran
las bases de pestañas y registro dañadas. La [prueba de paneles](panels.txt)
incluyó rotación y ventana flotante.

Los [22 trabajos](ci.json) pasaron en la nueva revisión. Se comprobaron las huellas de los
[artefactos](actions.json) y las [seis APK](builds.json). Cada par sin
firmar del piloto y del canal de entrega coincidió byte por byte. Los
102 binarios nativos y 540 recursos coincidieron en las seis APK. Las
pruebas de actualización del código 13 al 33 con firma temporal
conservaron los datos de [Android 10](upgrade-29.txt) y
[Android 15](upgrade-35.txt). El [piloto](pilot-installation.txt) y el
[canal de entrega](installation.txt) se verificaron por separado con
firmas de ensayo. La [APK dañada](package-install.txt) fue rechazada.

Siguen pendientes la validación de Android ARM64 en teléfono y tableta,
la jornada de ocho horas, energía y temperatura, la firma del propietario
y la prueba integral de 1.0. Para revisar el laboratorio desde la raíz
extraída en Linux x86_64 con Python 3.11 o posterior usa lo siguiente.

~~~sh
sha256sum -c SHA256SUMS
python3 docs/f2a92ef/arranque.py
python3 docs/f2a92ef/comparar.py
python3 docs/3ea34a2/revisar.py
python3 tests/task_json.py ./neb-linux-x86_64
python3 android/tools/check-doctor.py docs/f2a92ef/linux-local.jsonl --mode quick --os linux --arch x86_64
~~~
