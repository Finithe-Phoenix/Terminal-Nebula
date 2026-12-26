# Nebula 0.4.24 · Del primer comando a la actualización

[Revisión 24dce76](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/24dce76)
· [Trabajo android-journey](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51982971423/job/160726970050)
· [23 trabajos aprobados](ci.json) · [Huellas de artefactos](artifacts.json)
· [Protocolo](../JOURNEY.md)

El mismo proyecto pasó por los seis pasos del recorrido en un emulador
Android 15 x86_64. La primera parte utilizó una tableta de 1200 × 840
sin red predeterminada. Se reactivó la red en la segunda parte y se usó
un servidor OpenSSH local del ejecutor mediante un túnel de ADB.

| Paso | Resultado | Evidencia |
|---|---|---|
| Abrir y redimensionar dos paneles | El divisor pasó de 600 a 680 px. El editor mantuvo el borrador en memoria. | [Paneles](reattached.png) |
| Desconectar y regresar | El contador avanzó de 22 a 26 mientras la interfaz estuvo cerrada. Volvieron las shells 3324 y 3813. | [Informe local](journey.json) |
| Consultar un fallo y usar una pestaña privada | Código 17 en la pantalla y el JSON de la otra terminal. La interfaz midió 37 ms, incluidos 5 ms de la tarea. Los dos marcadores sintéticos no aparecieron en los 12 archivos revisados. | [Estado](exit17.png) · [Comandos](journey.txt) |
| Forzar la detención y reiniciar Android | Se recuperaron las dos carpetas y el divisor con procesos nuevos. Los dos archivos de control conservaron una sola línea. | [Reinicio](reboot.txt) · [Restauración](reboot-restored.png) |
| Editar, confirmar, probar y transferir | Python ejecutó las aserciones del segundo commit. Se comprobó la huella de OpenSSH. El archivo enviado y el recibido por SFTP coincidieron byte por byte con el original. | [Git](second-commit.png) · [Servidor](ssh.txt) · [Envío](sent.png) · [Recepción](received.png) |
| Restaurar y actualizar | La copia cifrada de 2146 bytes sobrevivió a la desinstalación de prueba. La versión 13 restauró el proyecto en limpio y se actualizó a la 33 conservando el UID. Ocho archivos idénticos, dos paneles, tema verde y prueba de Python con código 0 en ambas aperturas. | [Antes](project-restored.png) · [Después](project-updated.png) · [Informe](delivery.json) |

El [registro de la segunda fase](delivery.txt) y los [metadatos de las dos APK](compatibility.json)
corresponden a la misma ejecución. Para verificar los informes sin instalar
nada, descarga los artefactos `nebula-terminal` y `nebula-upgrade-base`
de la [ejecución original](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51982971423).
Extrae cada APK en una carpeta distinta y ejecuta desde el repositorio lo siguiente.

~~~sh
python3 android/delivery.py docs/24dce76 actual/app-debug.apk anterior/app-debug.apk 24dce76e762d33a4d62f13eee70f82abd8f220df
~~~

Las dos APK del ensayo compartían una [firma temporal](signing.txt).
La instalación de la ejecución anterior usaba otra firma. Las bibliotecas
[ARM64 y x86_64](native-check.txt) se comprobaron en la APK. Los resultados
de [Linux x86_64](linux.txt) se registraron por separado. La prueba no
acredita hardware Android ARM64, la red de un equipo, la jornada de ocho
horas ni la actualización de una candidata firmada por el propietario.

**El historial Git se conserva aparte.** La copia de Nebula omite `.git`
y los archivos `.bundle`. Guarda el repositorio antes de cambiar de
instalación. No desinstales una aplicación con datos para forzar una actualización.
