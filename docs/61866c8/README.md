# Nebula 0.4.23 · Resultados de tareas entre terminales

[Revisión 61866c8](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/61866c8)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51964806060)
· [Informe interactivo](Arranque.html)

Android 10 o posterior, ARM64 o x86_64. La [firma de depuración](signing.txt)
cambió respecto a 0.4.22. Usa un entorno de pruebas limpio. Conserva la
versión anterior y verifica una [copia externa](../BACKUPS.md) antes de
migrar. Para instalar en el equipo consulta el [canal de piloto](../PILOT.md).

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

## Primer informe de Android por ventana

El [protocolo](../PERFORMANCE.md) conserva las
[cuatro condiciones anteriores](../94b9d62/README.md) y añade las fases
del cuadro declaradas por FrameMetrics. Las [120 aperturas](startup.json)
de la APK de medición se ejecutaron sin red en Android 15 x86_64 emulado.
Cada celda muestra mediana y p95 en milisegundos para 30 observaciones.

| Hasta el prompt con foco | Proceso nuevo | Regreso |
|---|---:|---:|
| Instalación vacía | 519,53 / 828,22 | 86,35 / 134,14 |
| Resultado y archivo guardados | 501,89 / 782,65 | 93,44 / 170,97 |

| Fase del primer informe | Vacía | Con datos |
|---|---:|---:|
| Medida y disposición | 74,02 / 95,43 | 69,13 / 108,28 |
| Dibujo | 3,39 / 12,09 | 2,66 / 11,16 |
| Sincronización | 0,38 / 2,63 | 0,42 / 5,50 |
| Órdenes gráficas | 119,33 / 152,35 | 120,73 / 152,81 |
| Intercambio de búferes | 92,75 / 104,86 | 93,06 / 103,56 |
| GPU | 95,57 / 104,79 | 94,33 / 103,22 |
| Total del cuadro | 300,09 / 364,35 | 289,33 / 366,79 |

Android indicó primer dibujo en 30 de 30 informes sin datos y en
30 de 30 con datos. El observador no registró pérdidas de
informes al inicio. Una etapa sin 30 valores válidos se indica con guiones.
Las duraciones pueden solaparse. No se puede deducir el tiempo de
presentación física de un cuadro ni el rendimiento de la GPU de una tableta.
La segunda apertura en frío se hizo después de la primera y puede
beneficiarse de la caché. No se comparan como un ensayo controlado de
velocidad entre versiones distintas.

Con datos, el 94,66 % de la espera total para entregar la lectura
de pestañas coincidió con el primer dibujo hasta el siguiente mensaje de
la interfaz. La mediana de tiempo en ese tramo fue de
276,38 ms, con 3,03 ms de CPU
del hilo principal. En la [prueba de teclado](latency-benchmark.json)
se midieron 16,89 / 23,94 ms en el eco y 25,50 / 36,12 ms
en el cambio de pestaña. Los objetivos de p95 son inferiores a 500 ms
en frío, 150 ms al volver, 16 ms para el eco y 50 ms para cambiar de pestaña.

En los diez minutos en reposo de la variante depurable, los picos de PSS
fueron 28,63 MiB en [Android 10](idle-29.json)
y 38,47 MiB en [Android 15](idle-35.json).
La CPU media de la app fue de 0,07 % y
0,08 % de un núcleo, respectivamente.

## Persistencia y distribución

En [Android 10](twenty-29.txt) y [Android 15](twenty-35.txt) se
reconectaron 20 shells vivas. Tras una interrupción se restauraron
20 carpetas en procesos nuevos sin repetir comandos en
[API 29](restore-29.txt) y [API 35](restore-35.txt). Las pruebas
independientes de 100 000 líneas pasaron en [API 29](history-29.txt) y
[API 35](history-35.txt). Estas seis pruebas verificaron que se preservaran
las bases de pestañas y registro dañadas. La [prueba de paneles](panels.txt)
incluyó rotación y ventana flotante.

Los [22 trabajos](ci.json) pasaron. Se comprobaron las huellas de los
[artefactos](actions.json) y las [seis APK](builds.json). Cada par sin
firmar del piloto y del canal de entrega coincidió byte por byte. Los
102 binarios nativos y 540 recursos coincidieron en las seis APK. Las
pruebas de actualización del código 13 al 32 con firma temporal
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
python3 docs/61866c8/arranque.py
python3 tests/task_json.py ./neb-linux-x86_64
python3 android/tools/check-doctor.py docs/61866c8/linux-local.jsonl --mode quick --os linux --arch x86_64
~~~
