# Nebula · validación de teléfono y tableta ARM64

Esta guía reúne las herramientas de medición y comprobación de la revisión 46defc8. Para entrar
en la terminal usa tu APK instalada. No se incluyen APK ni claves.
El canal piloto utiliza la [firma privada del equipo](../PILOT.md).

## Empezar en la tableta

1. Abre la terminal en una instalación de pruebas. Ejecuta `neb --version`,
   `uname -m` y `neb doctor`. La arquitectura de Nebula debe ser aarch64.
   Con las herramientas activas se esperan tres ciclos y `Doctor OK`.
2. Abre [Ficha-ARM64.html](Ficha-ARM64.html) en un navegador que permita
   archivos HTML locales. Registra el dispositivo y el canal. Usa una
   ficha distinta por teléfono o tableta. Cada cambio queda en memoria
   hasta que exportes el JSON. Comprueba la descarga antes de cerrar y
   utiliza **Abrir ficha** para retomarla. Conserva las fichas en privado.
3. Sigue el [protocolo de 38 comprobaciones](../PRUEBA-ARM64.md).
   Al registrar una prueba incluye la referencia al informe que la
   respalda. Anota los fallos con pasos breves para reproducirlos.
   Evita identificadores de dispositivo, cuentas, credenciales y datos
   privados de los proyectos.

## Mediciones y pruebas de larga duración

Conecta un solo dispositivo de pruebas a un ordenador de confianza con
Python 3.10 o posterior, ADB y el instalador firmado. Para energía, usa
ADB inalámbrico y desconecta la alimentación externa. Mantén el mismo
canal e instalador durante cada serie.

- [Mediciones de CPU, memoria y batería](../PERFORMANCE.md#memoria-cpu-y-batería-por-adb).
  Empieza con cinco segundos de acceso. Continúa con diez minutos en
  reposo y dos series de treinta minutos para energía.
- [Entrada por panel y jornada de ocho horas](../DOCTOR.md).
  La terminal crea informes JSONL locales y los verificadores del kit
  revisan sus tiempos y estructura sin ADB.
- [Copias y recuperación](../BACKUPS.md). Conserva los proyectos de
  la instalación original y el historial Git por separado.

Si trabajas con la [primera versión del piloto de equipo](../41c9a83/README.md),
utiliza su revisión completa `41c9a83d5be5c10a24e19261d1b42860dc16293c`
y la huella **después** de firmar. Para otras APK utiliza los datos
respectivos. En los ejemplos del protocolo puedes definir directamente
la variable REVISION si los artefactos de firma están en otra carpeta.

## Revisar este kit sin conectar un dispositivo

Desde la raíz del repositorio, en Linux, ejecuta

~~~sh
python3 tests/device_metrics.py
python3 docs/46defc8/verify-evidence.py
~~~

El primer programa de Python usa datos sintéticos. El segundo revisa las
cuatro mediciones cortas contra las huellas de las APK de ensayo de
[GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51950240849).
Se identifica la revisión de las herramientas en [ci.json](evidencia/ci.json)
y las fuentes en [sources.json](evidencia/sources.json). Las huellas
temporales sirven para la prueba en Android 15 x86_64 emulado. El kit
también conserva las dos mediciones largas de reposo en emulación.
Las marcas de la ficha son declaraciones del operador y las comprobaciones
de coherencia no acreditan por sí solas una prueba física. Los resultados
de Android ARM64 siguen pendientes.

Las guías generales remiten al repositorio para el código completo y las
pruebas históricas.

## Alcance de las pruebas de CI

Las muestras de cinco segundos en los cuatro canales comprueban que ADB
puede leer el proceso correcto y cotejar su instalador. No son una
medición del consumo en reposo. Las series de diez minutos, con una shell,
corresponden únicamente a la variante debug en emuladores x86_64.

| Android | Muestras | PSS máximo de la app | CPU media de la app sobre un núcleo |
|---|---:|---:|---:|
| 10 | 21 | 27 903 KiB | 0,0583 % |
| 15 | 21 | 39 726 KiB | 0,0717 % |

El trabajo de Android 10 pidió 128 MiB al configurar la máquina virtual.
El valor informado por `dalvik.vm.heapsize` fue de 512 MiB. Este campo no
determina el límite de crecimiento efectivo de cada proceso. El ensayo
terminó sin el fallo anterior de memoria. Falta comprobar si la
configuración lo evita de forma sostenida.

En el primer intento de la prueba de teléfono Android 15, ADB perdió
la conexión después de exportar y comprobar el repositorio Git en Linux.
La repetición usó la misma revisión.
