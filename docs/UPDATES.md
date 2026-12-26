# Actualizar Nebula sin perder proyectos

Antes de instalar, termina las tareas, guarda el trabajo de los editores y
verifica una [copia cifrada externa](BACKUPS.md). Exporta los repositorios
con sus commits y copia por separado los archivos ocultos que necesites.
Conserva la versión instalada hasta verificar que puedes recuperar el trabajo.
Las APK de depuración usan firmas temporales que pueden cambiar entre
ejecuciones de GitHub Actions. Para pruebas continuas utiliza el
[canal privado del equipo](PILOT.md) con su propia firma estable.

## Comparar dos instaladores en el ordenador

El [verificador local](../android/tools/check-update.py) recibe como primer
argumento la APK original de la instalación y como segundo la candidata.
Necesita Python 3.10 o posterior y Android SDK Build Tools. No instala
nada, no abre ADB y no modifica los dos archivos. Parte de un instalador
original de procedencia conocida y verifica por separado el origen de la
APK nueva. Un certificado de depuración no acredita al propietario.

```sh
python3 android/tools/check-update.py instalada.apk nueva.apk \
  --build-tools "$ANDROID_HOME/build-tools/35.0.0"
```

El programa utiliza `apksigner verify` y `aapt dump badging`. Devuelve
un informe JSON con la identidad del paquete, las versiones, la API mínima,
las arquitecturas y las huellas SHA-256 de las APK y del certificado público.
La comprobación de Nebula exige un código de versión superior, el mismo
identificador, modo de depuración y certificado único y conservar los
dispositivos compatibles. No evalúa rotaciones de clave ni paquetes
divididos. La aceptación final depende del instalador de Android.

Si la firma difiere, conserva la aplicación actual y busca una compilación
firmada por el mismo propietario. Desinstalar borra los datos privados.
No se distribuyen claves de firma con el proyecto.

## Qué comprobar al abrir

1. Actualiza sobre la instalación existente. Android termina los procesos
   de la versión anterior. Si se ofrece **Restaurar**, revisa la lista y
   los códigos de salida antes de continuar.
2. Confirma los nombres de los paneles, la selección y las carpetas con
   `pwd`. Son shells nuevas. No se repiten las órdenes anteriores y las
   pestañas privadas quedan fuera de la recuperación.
3. Comprueba `neb list`, `neb workspace list` y `neb tool verify`.
   Las herramientas que retiraste deben seguir retiradas. En los
   repositorios utiliza `git status` y `git log -1` si Git está activo.
4. Si la barra dice **Temporal**, Nebula no pudo leer el estado previo.
   Las pestañas abiertas en este servicio no reemplazarán la disposición
   guardada. Guarda tus cambios, verifica el espacio libre y la versión
   instalada. Tras corregir el problema, reinicia el servicio y revisa
   la oferta de recuperación. Desconectar solo la vista mantiene el
   mismo servicio. El modo temporal se aplica a la disposición de
   pestañas. Los cambios en archivos y las tareas pueden seguir guardándose.

Una corrección posterior a una actualización fallida debe mantener la
firma del propietario y reconocer el esquema instalado. Una versión
antigua puede no entender las bases nuevas. Conserva la copia externa
hasta completar todas las comprobaciones.

## Prueba automatizada en emuladores desechables

CI recompila la [versión 0.4.4, código 13](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/9fdf234c1d499966a98c2e78ea74408b45bb109a)
y la candidata con la misma firma temporal en un único ejecutor. Se
comparan las dos APK y se verifican las huellas de los paquetes instalados.
Los trabajos `android-upgrade-10` y `android-upgrade` usan Android 10
y 15. El guion de CI requiere emulación y rechaza una instalación existente.

La instrumentación crea un repositorio Git, ejecuta Python, guarda un
proyecto y una tarea con código 17, retira Python y registra paneles en
el esquema 2. Tras instalar con `adb install -r` comprueba el UID, el
esquema 3, el resultado de la shell cerrada, la exclusión de la privada,
las variables, las preferencias, las rutas de herramientas y la ausencia
de comandos repetidos. También comprueba una lectura fallida simulando
un esquema posterior en esos datos de prueba. Cada informe de CI incluye
`compatibility.json` y `upgrade.txt`.

El ensayo reproduce una actualización entre pilotos recompilados. La
actualización desde la futura beta con firma definitiva en ARM64 físico
sigue pendiente en H19 y H20.
