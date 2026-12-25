# H08 · Recuperación tras interrupción

[Código cd4cdef](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/cd4cdefefbbc8477aea90169ecc22ad3aba87f03) · [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51838682642) · [Guía de recuperación](../RECOVERY.md)

Los cuatro trabajos de esta ejecución pasaron. La APK de depuración de
`nebula-terminal` tiene SHA-256
`7d6cda536be45a67a5cce21c074bcc4a2a191cdd7b63d8164de98f289c23a511`.
La prueba instaló la misma APK en ambos emuladores x86_64.

| Entorno | Prueba | Resultado |
|---|---|---|
| Android 10, API 29 | Reiniciar el emulador y comprobar que cambió el identificador de arranque | [Se ofrece localdev](restart.png). Al restaurar, la shell lee el archivo y el contador sigue en [una línea](reboot.png) |
| Android 15, API 35 | Desconectar y volver con el servicio vivo | Las shells conservaron los PID 2542 y 4600. Se recibió la salida pendiente |
| Android 15 | Terminar sh 1 con salida 17 y forzar la detención con sh 2 y sh 3 abiertas | El [aviso](interrupted.png) distingue el resultado anterior y las dos carpetas recuperables. Se abrieron [sh 2 en localdev](recovered.png) y [sh 3 en project](restored-third.png). Se conservó la selección de sh 2 con nuevo PID 5919. Una sola escritura en el archivo de control |
| Android 15 | Eliminar la carpeta de sh 3 durante la interrupción | La shell abrió [HOME](missing.png). Se conservaron ambas pestañas |
| Android 15 | Provocar un conflicto de unicidad en SQLite, exceder el límite de seis pestañas y volver a leer la base | Las filas anteriores se conservaron. La parada explícita dejó la disposición vacía |
| Linux x86_64 | Migración inválida, versión futura, cuota, SQLite lleno, escritor interrumpido, diez escritores simultáneos | Estado anterior recuperable. 500 ejecuciones, 170 consultas e integridad correcta |
| ARM64 | Compilar, inspeccionar las dos entradas ELF de la APK y comparar las bibliotecas con las de la compilación anterior | Biblioteca JNI y ejecutable Android ARM64 presentes, segmentos alineados a 16 KiB. [Prueba física pendiente](../PRUEBA-ARM64.md) |

Los dos registros de fallos de emulador estaban vacíos. En una ejecución
anterior, Android 15 intercambió las dos primeras letras de una orden durante
la activación del teclado. En esta revisión las teclas directas pasan por la
terminal antes del método de entrada. Ambos emuladores aceptaron la secuencia
alfanumérica de control. Queda por probar la variedad de teclados físicos e
idiomas de los equipos.
