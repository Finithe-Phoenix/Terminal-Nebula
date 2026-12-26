# Del editor a la recuperación tras reinicio

[Resultado de la primera prueba en Android 15](ac233d0/README.md)

El trabajo `android-journey` de [Nebula CI](../.github/workflows/ci.yml)
prueba la parte local de la [secuencia de aceptación](../ROADMAP.md).
Usa una sola instalación nueva de la APK debug en Android 15 x86_64,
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

## Revisar el informe

Descarga los artefactos `emulator-journey` y `nebula-terminal` de la
misma ejecución de Actions. Desde la revisión correspondiente comprueba
el JSON con el SHA completo del commit y la APK de esa ejecución.

~~~sh
python3 tests/journey.py
python3 android/journey.py ruta/journey.json ruta/app-debug.apk "$(git rev-parse HEAD)"
~~~

Contrasta el informe con `journey.txt`, los avisos de recuperación,
las capturas y los registros de ANR. El programa de comprobación valida
la coherencia de los datos y la huella de la APK. La ejecución desde la
interfaz y la inspección de archivos solo ocurren en el emulador desechable.
La prueba reinicia el emulador y está restringida a Actions.

La sesión viva se comprueba desde otra actividad de la misma aplicación.
Quedan pendientes la validación física ARM64 y el recorrido completo con
SSH/SFTP, copia cifrada, reinstalación y actualización firmada de la candidata.
Los ensayos específicos de esos componentes tienen sus propios trabajos.
