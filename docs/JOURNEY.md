# Del editor a la recuperación y la actualización

[Recorrido de seis pasos en Android 15](24dce76/README.md) · [Primera prueba local](ac233d0/README.md)

El trabajo `android-journey` de [Nebula CI](../.github/workflows/ci.yml)
ejecuta la [secuencia de aceptación](../ROADMAP.md) en dos fases.
La fase local empieza con una instalación limpia de la APK debug en Android 15 x86_64,
con pantalla de 1200 × 840 a 160 dpi y datos sintéticos. Activa el modo
avión y desactiva Wi-Fi y datos. Comprueba la ausencia de red predeterminada
al inicio, tras detener la app y después de reiniciar Android.

1. Abre dos columnas. En la izquierda ejecuta un contador en `clock`.
   En la derecha escribe una aserción de Python en `neb edit` desde
   `repo`. Mueve el divisor con un gesto y comprueba que el archivo
   aún no se ha creado.
2. Desconecta la actividad. Con el servicio en primer plano y la
   actividad ausente, toma dos lecturas del contador separadas por
   cuatro segundos. Abre otra instancia de la interfaz, revisa la
   pantalla del editor y el divisor, guarda el archivo y verifica su
   contenido. Las dos shells deben responder con sus PID originales
   y las carpetas correctas. El contador se detiene desde el otro panel.
3. Ejecuta una tarea con salida 17 en la derecha. Lee el código,
   tiempo y carpeta en la interfaz. Consulta la tarea por nombre con
   `neb list --json` desde la izquierda. La duración del comando
   incluye el coste del lanzador y puede diferir de la duración de la tarea.
   Abre una pestaña privada, ejecuta una línea sintética con salida 19,
   comprueba el texto accesible y vuelve a la pestaña normal.
4. Fuerza la detención. Con la app detenida, busca dos marcadores de
   entrada y salida en los archivos regulares de `databases`, `shared_prefs`
   y `files`, incluidos diarios SQLite, en UTF-8 y ambas variantes UTF-16.
   El análisis se hace en memoria. Se exige encontrar ambas bases y tres
   archivos de control. Se descarta el contenido al terminar. La búsqueda
   cubre los marcadores literales en esos directorios. Quedan fuera el
   teclado del sistema, las copias externas y los datos codificados.
5. Restaura manualmente dos shells nuevas tras el aviso. Repite después
   de un reinicio con distinto identificador de arranque. Revisa el divisor,
   las carpetas, el archivo guardado y que los dos efectos en disco hayan
   ocurrido una sola vez. Android puede reasignar números de PID al reiniciar.
6. Inicializa un repositorio Git, confirma el archivo recuperado, extrae
   la versión de HEAD, compara sus bytes y ejecuta la prueba con Python.

## Continuación en el mismo emulador

El archivo `delivery.json` identifica el informe anterior por su SHA-256.
La segunda fase requiere el mismo proyecto, la misma ejecución y la APK
que se identificó en la primera fase. Los números 13 y 33 son los códigos
de versión de las APK 0.4.4 y 0.4.24. Ambas llevan el certificado temporal
del mismo ejecutor.

1. Modifica el script de Python recuperado. Crea un segundo commit y
   comprueba que el contenido de HEAD coincida con el archivo local y
   que Python ejecute las dos aserciones.
2. Reactiva la red de Android y espera a que haya una red predeterminada.
   OpenSSH escucha solo en la dirección local del ejecutor. Un túnel
   `adb reverse` permite conectar al emulador sin publicar un servidor
   en Internet. La aplicación presenta la huella SSH. Antes de confirmar
   se contrasta con el valor de `ssh-keygen` del servidor de ensayo.
   Se autoriza la clave pública generada en la aplicación. Se envía
   `repo/check.py` y se recibe en `repo/received.py`. Se comparan los
   bytes del commit, el servidor y el archivo recibido.
3. Guarda el espacio de trabajo `Equipo` con dos paneles y la apariencia
   verde. Exporta una copia cifrada con el selector de documentos de
   Android y comprueba el documento en Descargas. La contraseña de ensayo
   permanece en memoria durante esta fase. La copia, las claves privadas
   y los campos de contraseña se mantienen fuera del artefacto.
4. Solo en el emulador desechable, tras verificar la copia y la identidad
   de la aplicación, desinstala la APK de ensayo. Instala la versión 13
   y verifica que el proyecto no exista y que el documento externo conserve
   la misma huella. Restaura la copia. Abre ambos paneles, compara los ocho
   archivos con la instalación inicial y ejecuta el archivo recibido.
5. Actualiza a la versión actual sin desinstalar la anterior. Comprueba el
   certificado, las huellas de las APK y el UID de Android. Abre el proyecto
   desde cero después del aviso de interrupción. Repite las comprobaciones
   de archivos, rutas, apariencia y ejecución. Ninguna de las dos aperturas
   debe incluir comandos de inicio o un perfil SSH activo.

Se comparan los archivos visibles `check.py`, `unit.py`, `received.py`
y `once` de `repo`, junto con `ticks`, `stop`, `tasks.json` y `once`
de `clock`. **El historial Git se conserva por separado.** La copia
de Nebula omite `.git` y los archivos `.bundle`. Antes de migrar un
proyecto real, consulta la [guía de copias](BACKUPS.md).

## Revisar el informe

Descarga los artefactos `emulator-journey` y `nebula-terminal` de la
misma ejecución de Actions. Para la segunda fase descarga también
`nebula-upgrade-base` en otra carpeta. Desde la revisión correspondiente comprueba
el JSON con el SHA completo del commit y la APK de esa ejecución.

~~~sh
python3 tests/journey.py
python3 tests/delivery.py
python3 android/journey.py evidencia/journey.json actual/app-debug.apk "$(git rev-parse HEAD)"
python3 android/delivery.py evidencia actual/app-debug.apk anterior/app-debug.apk "$(git rev-parse HEAD)"
~~~

Contrasta los informes con `journey.txt`, `delivery.txt`, los avisos de recuperación,
las capturas y los registros de ANR. El programa de comprobación valida
la coherencia de los datos y la huella de la APK. La ejecución desde la
interfaz y la inspección de archivos solo ocurren en el emulador desechable.
La prueba reinicia el emulador y está restringida a Actions.

La sesión viva se comprueba desde otra actividad de la misma aplicación.
El servidor de prueba es local y las versiones son de depuración. Quedan
pendientes el recorrido con la candidata firmada por el propietario,
la prueba en una red de equipo y la validación física ARM64.
