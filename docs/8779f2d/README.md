# Piloto 0.4.6-tabs · 20 terminales

[Revisión 8779f2d](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/8779f2d) · [Compilación y pruebas](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51890525687) · [Guía del buscador](../PANELS.md)

Se probó la APK de depuración de la revisión 8779f2d, versión 15.
SHA-256 `e2b18d8c4fc9aa0fee22caa8dcf3eb056f0fd97665592642ff0ab0878b6ba5e9`.
Se inspeccionaron [ambas arquitecturas](abis.txt). La primera prueba de
la [revisión anterior](../2d298a8/README.md) usa otra compilación.

| Android 10 | Android 15 |
|---|---|
| ![Buscador de sesiones](switcher-29.png) | ![Selector de pestañas](switcher-35.png) |
| [Registro de API 29](capacity-29.txt) | [Registro de API 35](capacity-35.txt) |

Los dos emuladores x86_64 abrieron veinte shells locales y rechazaron
la pestaña 21. Cada terminal recibió 1000 líneas. La prueba ampliada
verificó que las veinte mostraran las filas 499 y 500 al retroceder
500 posiciones y que recuperaran las filas 999 y 1000 al volver.
La búsqueda por nombre y por número, la reconexión a los mismos PID
y la restauración manual tras detener la app pasaron en los dos sistemas.

| Lectura de memoria PSS del proceso de la app, en KiB | Android 10 | Android 15 |
|---|---:|---:|
| Al abrir una shell | 35 617 | 45 239 |
| Con veinte abiertas | 47 039 | 54 207 |
| Tras la salida de comandos | 51 303 | 52 159 |
| Tras retroceder en cada terminal | 53 717 | 56 375 |
| Después de restaurar las carpetas | 41 535 | 56 774 |

Son lecturas puntuales. Los procesos hijos quedan fuera de la medida.
En el ensayo separado de [dibujo](performance.txt) con dos shells y
cuadrícula de 16 × 146, el percentil 95 con reutilización fue de
39,33 ms al teclear y 58,30 ms al cambiar de pestaña. Se superaron los
objetivos de 16 y 50 ms. El [ensayo de cinco segundos](collector-smoke.json)
comprueba el acceso a los contadores desde ADB. Quedan pendientes
la [prueba física ARM64](../PRUEBA-ARM64.md) y la medición prolongada.

Antes de sustituir una instalación anterior, verifica una [copia externa](../BACKUPS.md).
Conserva también el historial de Git y los archivos ocultos por separado.
Las firmas de depuración pueden cambiar entre compilaciones.

## Seguimiento del arranque

En un [intento anterior de Android 15](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51889598150/job/160432897345),
Android registró un bloqueo de entrada por falta de una ventana con foco.
Se había mostrado la terminal antes de que Android pudiera dirigirle
las teclas. En la revisión 8779f2d el flujo completo terminó correctamente.
Se mantiene pendiente investigar la frecuencia del incidente en H19.

En los ensayos siguientes se comprueban tanto el foco de la ventana como
el de la terminal antes de enviar la primera orden. El script registra
el resultado en `startup-focus.txt` y comprueba los eventos de bloqueo
de la aplicación al terminar en el emulador. Esas lecturas diagnósticas
incluyen el tiempo de ADB y del inspector de interfaz. Para medir el
arranque de la app se requieren tiempos del propio dispositivo.
