# Nebula 0.4.15-doctor · Diagnóstico para equipos

[Revisión 3100c48](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/3100c48)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51918975644)
· [Guía del diagnóstico](../DOCTOR.md)

**Conserva cualquier instalación anterior con datos.** Las firmas de
este piloto y del 0.4.14 distribuido son distintas. Android rechazará
el reemplazo directo. Antes de cualquier cambio verifica una
[copia cifrada externa](../BACKUPS.md) y conserva por separado los
repositorios Git y archivos ocultos. [Guía de actualización](../UPDATES.md).

La APK de depuración tiene código de versión 24 y SHA-256
`63d32adb91a491ba8972d4849cb0d2e7aeb85785ead0bbc40c4f31c43b93743e`.
Se comprobaron los mismos 102 binarios ARM64 y x86_64 en la
[APK de depuración](debug.txt) y la [variante de medición](benchmark.txt).

## Diagnóstico en Android

Los 17 trabajos finalizaron correctamente. Los tres emuladores x86_64
detectaron la retirada de Git en la fase de herramientas. Tras reactivarlo
se validaron tres ciclos por dispositivo. Los tiempos incluyen los tres
ciclos y la sincronización de resultados. La modalidad de ocho horas
requiere una validación distinta.

| Emulador | Git retirado | Informe completo | Pantalla |
|---|---|---|---|
| Teléfono Android 10 | [Detectado](phone-29-disabled.jsonl) | [2 794 ms](phone-29.jsonl) | [Captura](phone-29.png) |
| Teléfono Android 15 | [Detectado](phone-35-disabled.jsonl) | [1 443 ms](phone-35.jsonl) | [Captura](phone-35.png) |
| Tableta Android 15 | [Detectado](tablet-35-disabled.jsonl) | [2 300 ms](tablet-35.jsonl) | [Captura](tablet-35.png) |

En una pantalla estrecha con teclado visible la duración de cada ciclo
puede dividirse entre dos líneas. El informe conserva el valor completo.
Se comprobó el [flujo de desarrollo sin red](offline.txt) y la
[reconexión de los cuatro paneles](panels.txt) en tableta.

![Cuatro terminales en la tableta emulada](panels.png)

## Prueba de Linux x86_64

Con el ejecutable descargado de GitHub Actions el [diagnóstico breve](linux.jsonl)
completó tres ciclos en 158 ms. En una prueba aparte, cuatro clientes
simultáneos pasaron el diagnóstico sin tocar las tareas existentes.
Se rechazaron informes duplicados, archivos existentes y la invocación
desde un entorno marcado como privado.

En una compilación local del mismo código, el [ensayo interrumpido](interrupted-linux.jsonl)
conservó tres ciclos a los 0, 60 y 120 segundos. El verificador lo rechazó.
En el [ensayo con una pausa](delay-linux.jsonl) de 77 segundos se detectó
el retraso al intentar iniciar el segundo ciclo.

Durante [diez minutos de ejecución en paralelo](four-linux.txt) se conectaron
cuatro clientes en once ocasiones cada uno. Se recuperaron los mismos
cuatro PID y las variables de cada shell tras interrumpir deliberadamente
los diagnósticos. Los informes de [API](api-partial.jsonl),
[interfaz](ui-partial.jsonl), [compilación](build-partial.jsonl) y
[pruebas](test-partial.jsonl) son parciales. Este ejercicio verifica 44
reconexiones con carga periódica en Linux. Sigue pendiente la jornada
completa de ocho horas en dispositivos Android ARM64.

## Actualización y sesiones en emuladores x86_64

Las [huellas de certificados](signing.txt) corresponden al anterior
piloto 0.4.14 distribuido, la recompilación de 0.4.4 y el nuevo piloto.
Solo los dos últimos comparten certificado. Se compararon con la
[ficha de las APK](compatibility.json) y se verificaron las firmas con
apksig. En [Android 10](upgrade-29.txt) y [Android 15](upgrade-35.txt)
se instaló el código 24 sobre el 13. Se conservaron los paneles, la tarea
con salida 17, el commit y la preferencia de herramientas. Se excluyó la
pestaña privada. Una lectura fallida del esquema tampoco borró la
disposición anterior.

| Comprobación | Android 10 | Android 15 |
|---|---|---|
| 20 PID y variables conservados | [Correcta](twenty-29.txt) | [Correcta](twenty-35.txt) |
| 20 shells nuevas tras cierre forzado, cero órdenes repetidas | [Correcta](restore-29.txt) | [Correcta](restore-35.txt) |
| Búsqueda con 100 000 líneas y reconexión | [Datos](history-29.txt) · [Imagen](match-29.png) | [Datos](history-35.txt) · [Imagen](match-35.png) |

## Rendimiento en Android 15 emulado

En la [APK de medición](latency-benchmark.json), con caché, el percentil
95 del eco del teclado fue de 20,88 ms y el de cambio de pestaña de
27,07 ms. En la [APK de depuración](latency-debug.json) fueron 60,25 ms y
45,15 ms. Las seis comparaciones de píxeles coincidieron en ambas.
[Muestras de medición](performance-benchmark.txt) · [Muestras de depuración](performance-debug.txt)
· [Comprobación del recolector](collector-smoke.json) · [Método](../PERFORMANCE.md).

De las [120 aperturas](startup.json), las 30 en frío con verificación
anticipada tuvieron una mediana de 598,40 ms y un percentil 95 de
668,04 ms. En los 30 retornos correspondientes fueron 104,29 ms y
141,81 ms. En esta ejecución el arranque en frío y el eco superaron los objetivos
de 500 y 16 ms. Se cumplieron los de retorno y cambio de pestaña de
150 y 50 ms. Son cifras de emulación compartida. H18 sigue pendiente.

## Copias y SSH

Se verificó el intercambio con OpenSSH y SFTP en [Android 10](ssh-29.txt)
y [Android 15](ssh-35.txt), incluida una interrupción de red, reconexión
explícita, comparación de 1 049 600 bytes y rechazo del cambio de huella.
Tras reinstalar en [Android 15](backup-35.txt) se recuperó una copia
externa cifrada que se abrió también en [Android 10](backup-29.txt).
Se comprobaron las sumas de los datos y los tres paneles. Las credenciales
SSH activas quedaron fuera de la copia.
