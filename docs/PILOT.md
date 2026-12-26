# Nebula Piloto para equipos

El objetivo es instalar y actualizar una versión interna sin root, Termux
ni acceso de GitHub a la clave del equipo. Hay tres aplicaciones distintas.

| Canal | Paquete | Instalación y actualizaciones |
|---|---|---|
| Pruebas rápidas | `dev.nebula.terminal.debug` | APK de depuración. La firma temporal puede cambiar en cada ejecución. |
| Nebula Piloto | `dev.nebula.terminal.pilot` | APK sin depuración. El responsable del equipo mantiene el mismo certificado privado para todo el grupo. |
| Entrega | `dev.nebula.terminal` | [Custodia del propietario](RELEASE.md). Reservada para la entrega. |

Cada paquete tiene un directorio privado propio. Conserva la instalación
actual. Para cambiar de canal verifica una [copia externa](BACKUPS.md),
guarda aparte los repositorios Git con su historial y revisa los archivos
ocultos. Instala en paralelo y comprueba los proyectos antes de retirar
la versión anterior. Las sesiones vivas se quedan en su aplicación.

## Antes de firmar

El responsable trabaja en un ordenador Linux de confianza con Python 3.10+,
JDK 17 y el SDK de Android con Build Tools 35.0.0 y Command-line Tools.
Define `ANDROID_HOME`. Usa un directorio privado en un sistema de archivos
local con enlaces físicos. Revisa los tres scripts de la revisión aprobada
antes de usarlos. El programa funciona sin red y no usa ADB.

1. Comprueba que GitHub Actions terminó correctamente para el commit
   revisado. Descarga `nebula-pilot-unsigned` y `nebula-pilot-unsigned-repeat`
   de esa misma ejecución y extrae en `primera` y `segunda`.
2. Verifica el commit en ambas copias de `toolchain.txt`, las sumas y
   el informe `pilot-reproducible.json` de `nebula-release-evidence`.
   Contrasta el SHA-256 con el que haya aprobado el responsable por un
   canal de confianza y asígnalo a `SHA256_APROBADO`. Las dos copias deben
   proceder de trabajos independientes. Dos archivos iguales por sí solos
   no prueban su procedencia.
3. Comprueba el paquete antes de tocar la clave. Todos los resúmenes
   SHA-256 se escriben en minúsculas, sin espacios ni separadores.

~~~bash
umask 077
(cd primera && sha256sum -c app-pilot-unsigned.apk.sha256)
(cd segunda && sha256sum -c app-pilot-unsigned.apk.sha256)
diff -u primera/toolchain.txt segunda/toolchain.txt
python3 android/tools/sign-pilot.py primera/app-pilot-unsigned.apk \
  segunda/app-pilot-unsigned.apk --sha256 "$SHA256_APROBADO" --initial --preflight
~~~

## Primera instalación

Elige un almacén de firma propio para este canal fuera del repositorio y
del directorio de distribución. Guarda una copia de recuperación bajo
control del equipo. Verifica el alias y la huella pública con `keytool -list -v`
en el ordenador de firma. No compartas el almacén ni las contraseñas.
Mantén la clave de producción separada. Las variables de abajo contienen
la ruta local, el alias y la huella pública. Introduce las contraseñas
únicamente en la terminal interactiva cuando las solicite `apksigner`.

~~~bash
python3 android/tools/sign-pilot.py primera/app-pilot-unsigned.apk \
  segunda/app-pilot-unsigned.apk --sha256 "$SHA256_APROBADO" --initial \
  --certificate "$HUELLA_PILOTO" --keystore "$ALMACEN" --alias "$ALIAS_PILOTO" \
  --output piloto-primero.apk > informe-inicial.json
~~~

El programa comprueba identificación, versión mínima, arquitecturas,
permisos, componentes, alineación y ausencia de depuración. Después de
firmar, verifica la firma, la huella esperada y todas las entradas de la
APK antes de crear la salida. Elige nombres nuevos para la APK y para
el informe. La shell puede truncar el informe al redirigir la salida.
Exige código de salida cero y estado `signed`. Distribuye únicamente la
APK firmada por un canal interno autorizado. Conserva el original firmado
y su informe. Prueba primero en un dispositivo de ensayo.

## Siguientes versiones

Repite las comprobaciones de origen con el nuevo commit y su nueva suma.
Usa `--previous` con la APK exacta distribuida. Si no tienes esa APK,
recupérala antes de continuar. Reserva `--initial` para el inicio del canal.

~~~bash
python3 android/tools/sign-pilot.py primera/app-pilot-unsigned.apk \
  segunda/app-pilot-unsigned.apk --sha256 "$SHA256_APROBADO" \
  --previous piloto-primero.apk --certificate "$HUELLA_PILOTO" \
  --keystore "$ALMACEN" --alias "$ALIAS_PILOTO" \
  --output piloto-siguiente.apk > informe-siguiente.json
python3 android/tools/check-update.py piloto-primero.apk piloto-siguiente.apk
~~~

Se exige el mismo firmante y un código de versión creciente. Firma una
sola vez para el grupo. Conserva la APK instalada si falla la validación.
Detén la distribución ante cualquier regresión. Corrige con un código
superior y la misma identidad. Evita desinstalar o forzar una bajada de
versión. Sigue la [guía de actualización](UPDATES.md) y verifica en un
dispositivo de ensayo el directorio, una tarea anterior y un archivo que
solo se haya escrito una vez antes de ampliar el despliegue.

El [protocolo de rendimiento](PERFORMANCE.md#memoria-cpu-y-batería-por-adb)
usa el instalador firmado para identificar los informes del canal piloto.

## Reunir los resultados del piloto

Prepara [dos fichas asociadas a la misma APK firmada](REVISION-ARM64.md).
El resumen local revisa el inventario de comandos, la entrada de los paneles,
la jornada y las mediciones de consumo sin incluir las notas del operador.

## Qué ensaya Actions

El trabajo `release-check` compara dos compilaciones, usa certificados
efímeros y ejecuta la herramienta local. La base de prueba usa el código
13 con el sufijo del nuevo canal añadido en el runner. Es una simulación
de una versión previa. Android 15 x86_64 debe admitir ambas aplicaciones
con UID distintos, rechazar otro firmante y mantener los datos al actualizar.
El [ensayo de 0.4.19](41c9a83/README.md) pasó en emulación.
El certificado de ese ensayo solo sirve como evidencia. Quedan pendientes
la firma del equipo y las pruebas físicas ARM64.
