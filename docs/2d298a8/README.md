# H18 · Veinte terminales Android y recuperación del trabajo

[Revisión 2d298a8](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/2d298a8) · [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51889598150) · [Prueba en Android 10](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51889598150/job/160429010117) · [Prueba en Android 15](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51889598150/job/160429010078)

Dos emuladores x86_64 abrieron veinte shells locales con PID, carpetas y
variables distintas. Tras cerrar y volver a abrir la interfaz, las veinte
mantuvieron su identidad y su estado. Después de detener la aplicación y
elegir **Restaurar**, Nebula abrió veinte shells nuevas en sus directorios
guardados. Ningún comando de la prueba se repitió.

| Android 10, API 29 | Android 15, API 35 |
|---|---|
| ![Buscador con veinte pestañas en Android 10](switcher-29.png) | ![Buscador con veinte pestañas en Android 15](switcher-35.png) |
| [Datos de Android 10](capacity-29.txt) | [Datos de Android 15](capacity-35.txt) |

## Cómo se comprobó

1. La [prueba de capacidad](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/2d298a8/android/app/src/androidTest/kotlin/dev/nebula/terminal/CapacityProbe.kt)
   crea pestañas con Ctrl + Mayús + T y ejecuta órdenes reales en cada PTY.
   Verifica veinte PID distintos, intenta abrir otra pestaña y comprueba
   que la selección y la disposición guardada no cambien.
2. Las veinte shells permanecen abiertas. Cada una ejecuta `seq 1 1000` por
   turnos para limitar los procesos externos simultáneos. El buscador
   elige primero la pestaña llamada Backend y después la número 7.
3. La actividad se cierra y las shells reciben otra orden con la interfaz
   desconectada. La prueba recorre las pestañas con Ctrl + Tab, compara
   los PID y las variables antes, durante y después de la desconexión.
4. En otro proceso de prueba, después de detener el piloto del emulador,
   se confirma la restauración. Se comprueban carpetas, nombre de pestaña,
   selección, veinte procesos distintos, variables limpias y un marcador
   de una sola línea por carpeta.
5. Las [pruebas de SQLite](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/2d298a8/android/app/src/androidTest/kotlin/dev/nebula/terminal/InputProbe.kt)
   migran de las versiones 1 y 2 a la 3. La segunda incluye un resultado
   17 y una pestaña con título, posición y divisores personalizados.
   Se comprueba la reapertura, el límite de veinte y la reversión de una
   escritura con identificadores duplicados.

## Memoria y alcance

PSS del proceso de la aplicación en KiB, medida en puntos concretos
mediante `Debug.getPss()`. Los procesos hijos quedan fuera del recuento.

| Estado | Android 10 | Android 15 |
|---|---:|---:|
| Una shell | 42 803 | 45 723 |
| Veinte shells | 46 134 | 54 341 |
| Tras 1000 líneas por shell | 50 144 | 57 704 |
| Tras recuperar las veinte carpetas | 41 873 | 56 501 |

En [tres ensayos adicionales de Linux](host.txt) con el mismo núcleo,
el [programa de prueba](../../tests/HostBench.java) ejecutó veinte
procesos `seq` de 20 000 líneas, uno por shell. Retrocedió 1000 filas
en cada terminal y comprobó el regreso a la salida en vivo al escribir.
La memoria PSS de la JVM con el núcleo JNI alcanzó entre 236 624 y
236 832 KiB tras la carga. La cuadrícula era de 48 × 140 y la carga
diferente de la prueba Android. Los tres ensayos terminaron sin hijos
pendientes.

APK de depuración 0.4.6-tabs, versión 15. SHA-256
`059547c9e01ba5323314f1cf5b567af0a816b35a2a8f246e7cec7a457367226f`.
Se inspeccionaron [las dos arquitecturas](abis.txt). Los teclados fueron
simulados. Quedan pendientes los dispositivos [ARM64 físicos](../PRUEBA-ARM64.md),
la prueba de presión de memoria y la retención con búsqueda de 100 000
líneas. Consulta [Paneles](../PANELS.md) para cambiar de sesión y
[Recuperación](../RECOVERY.md) para conocer los límites de la restauración.
