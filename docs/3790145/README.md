# Nebula 0.4.19 · Paneles y consumo en reposo

[Revisión 3790145](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/3790145)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51940833462)
· [Informe interactivo sin conexión](Paneles.html)

El piloto abre una vista de terminal. Cuando se divide la pantalla crea
las otras vistas necesarias. Después las reutiliza. La pestaña mantiene
su propio proceso, directorio y pantalla al dejar de estar visible.

**Instalación.** La APK de depuración requiere Android 10 o posterior
y admite arm64-v8a y x86_64. Tiene una [firma temporal](signing.txt)
distinta de la del piloto d8306f7 (0.4.18). Conserva la instalación
anterior y sus datos. Usa un dispositivo de pruebas limpio. Antes de
cambiar una instalación, verifica una [copia externa](../BACKUPS.md)
y conserva aparte el historial de Git y los archivos ocultos.

## Arranque de la terminal

La [primera serie](startup.json) y la [segunda](startup-repeat.json) sumaron
240 aperturas con la misma APK de medición, sin depuración, en Android 15
x86_64 emulado. La referencia crea cuatro vistas y el piloto crea una.
Ambos abren una sola shell. Cada par incluye un inicio en frío con los
datos de la aplicación vacíos y un regreso tras detener la actividad.
Se conservaron todas las muestras. La prueba exigió foco de teclado,
prompt, entrega del cuadro al sistema gráfico y ejecución posterior de
una orden. Al volver comprobó los PID y la variable de la shell.

En la tabla cada celda contiene la mediana y el percentil 95 en ms.
Se usaron 30 observaciones por celda en cada serie y 60 para el conjunto.
Se volvieron a ordenar las muestras individuales para calcular el total.

| Serie | Frío · cuatro | Frío · una | Regreso · cuatro | Regreso · una |
|---|---:|---:|---:|---:|
| Primera | 613,22 / 972,47 | 591,15 / 983,17 | 100,42 / 139,13 | 100,50 / 302,64 |
| Segunda | 609,05 / 675,21 | 613,26 / 900,30 | 97,83 / 134,11 | 89,08 / 139,04 |
| Conjunto | 613,22 / 859,22 | 602,34 / 900,30 | 99,08 / 135,91 | 91,62 / 241,23 |

La mediana combinada bajó un 1,8 % en frío y un 7,5 % al volver.
El p95 subió en los dos tipos de apertura en ambas series. Con una vista
se alcanzó el objetivo de menos de 500 ms en una de las 60 aperturas en
frío y el de menos de 150 ms en 55 de las 60 vueltas. Con cuatro vistas
fueron tres y 58, respectivamente. El intervalo de creación de la actividad
en frío pasó de 18,11 a 16,52 ms de mediana.

La muestra que fija el p95 de regreso con una vista fue la número 5 de
la primera serie. El prompt ya se veía en el predibujo a los 58,13 ms,
el foco se detectó a los 132,48 ms y el cuadro se entregó a los 241,23 ms.
En frío, la muestra 4 de la segunda serie alcanzó el primer predibujo a los
285,20 ms y el primer prompt a los 874,12 ms. La variabilidad entre series
impide atribuir estos tiempos a una única causa.

**Decisión de piloto.** Se conserva la creación a demanda en esta APK de
prueba porque limita las vistas iniciales a una, incluso con veinte
pestañas. No se ha demostrado una aceleración consistente ni una reducción
del PSS frente a la referencia. El hito H18 sigue abierto. Antes de
seleccionar el comportamiento estable hay que contrastar el foco y los
tiempos de cuadro en Android ARM64 físico, medir la primera división,
probar la batería y confirmar el coste en memoria con ambas configuraciones.

Las series de arranque de GitHub tienen el mismo nombre de artefacto.
Sus identificadores son 17909883144 y 17911236485, en ese orden.
Los dos trabajos bloqueados por el lanzador se repitieron antes de
realizar la segunda serie. Pasaron los 22 trabajos de Actions.

## Reposo, capacidad y teclado

Se mantuvo la APK de depuración en primer plano durante diez minutos
con una sola shell, sin introducir comandos durante la medición.
Ambos emuladores devolvieron el mismo PID desde la terminal al finalizar.
Se midió el PSS de la app cada 30 segundos y se calculó la CPU de cada
proceso por separado como porcentaje de un núcleo.

| Emulador | Muestras | CPU de la app | Pico de PSS | PSS final |
|---|---:|---:|---:|---:|
| [Android 10](idle-29.json) | 21 | 0,0650 % | 27,23 MiB | 27,22 MiB |
| [Android 15](idle-35.json) | 21 | 0,0867 % | 39,33 MiB | 39,33 MiB |

En los dos ensayos se cumplió el objetivo provisional de menos de 60 MiB
y menos del 1 % de CPU. La shell no acumuló ticks de CPU observables.
Un muestreo espaciado puede omitir picos breves. La lectura de memoria
puede generar actividad en la app. No se midió energía física.

- Los ensayos de [Android 10](twenty-29.txt) y [Android 15](twenty-35.txt)
  verificaron veinte pestañas con veinte procesos y una sola vista.
  Rechazaron el intento 21. La [restauración en Android 10](restore-29.txt)
  y [Android 15](restore-35.txt) recuperó veinte directorios en shells
  nuevas sin repetir órdenes. En una prueba independiente se buscó
  texto entre 100 000 líneas en [API 29](history-29.txt) y [API 35](history-35.txt).
- La [tableta](panels.png) mantuvo [cuatro procesos y su foco](panels.txt)
  al rotar, cambiar los divisores y reconectarse. El [teléfono](phone-35-input.jsonl)
  y la [tableta](tablet-35-input.jsonl) superaron la prueba de entrada.
  La [prueba sin conexión](offline.txt) creó y ejecutó un programa en
  Python y transfirió el repositorio Git a Linux.
- En [32 muestras por serie](latency-benchmark.json), la mediana y el p95
  del eco con caché fueron 16,71 y 37,75 ms. El cambio de pestaña con
  reutilización tardó 24,99 y 36,72 ms. El cambio quedó dentro de los
  50 ms previstos. El eco superó el objetivo de 16 ms.
- Los trabajos de reposo en Android 15 y tableta se repitieron al
  bloquearse Pixel Launcher. Las capturas de [reposo](launcher-idle.png)
  y [tableta](launcher-tablet.png) muestran el diálogo. Las dos repeticiones
  pasaron con la misma revisión. Los registros de cierre y de falta de
  respuesta de Nebula estuvieron vacíos en esos trabajos.

## Integridad

Las [dos compilaciones sin firmar](reproducible.json) fueron idénticas.
Las [cuatro APK](builds.json) tienen iguales 102 archivos nativos y
540 recursos. Los [avisos de Rust](notices.txt) corresponden a 179
dependencias resueltas. La [prueba de firma](installation.txt) rechazó la
sustitución con otro certificado. Para la [pareja con igual firma temporal](compatibility.json)
se conservaron los datos al actualizar de versión 13 a 28 tanto en
[Android 10](upgrade-29.txt) como en [Android 15](upgrade-35.txt).

En [Linux ARM64](arm64.txt) se comprobaron la entrada, el editor, las tareas
y las reconexiones. La mediana de [verificación del catálogo](verification.json)
fue de 11,15 ms. Sigue pendiente la validación en Android ARM64 físico de
teléfono y tableta, consumo, teclado externo, uso prolongado y firma estable.

## Verificar sin conectar un dispositivo

Desde la raíz del repositorio con Python 3.11 o posterior y sha256sum,
coloca la APK de depuración de la revisión como Nebula-3790145.apk y ejecuta

~~~sh
(cd docs/3790145 && sha256sum -c SHA256SUMS)
python3 android/tools/idle.py docs/3790145/idle-29.json Nebula-3790145.apk 3790145e42c5d638235cd6c22f8fab86a31895cd 29
python3 android/tools/idle.py docs/3790145/idle-35.json Nebula-3790145.apk 3790145e42c5d638235cd6c22f8fab86a31895cd 35
python3 docs/3790145/panels.py
~~~

El último paso vuelve a calcular el informe en docs/3790145/Paneles.html.
Los datos de arranque se contrastaron con app-benchmark.apk del artefacto
nebula-benchmark. Esta APK de laboratorio se mantiene fuera del paquete.
El [protocolo](../PERFORMANCE.md) describe la validación con ambas APK.
