# Nebula 0.4.24 · Primera prueba sin conexión en una instalación

[Revisión ac233d0](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/ac233d0)
· [Trabajo android-journey](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51976939986/job/160708590199)
· [Protocolo](../JOURNEY.md) · [Informe](journey.json)
· [Comandos sintéticos](journey.txt) · [Artefactos y huellas](artifacts.json)

En Android 15 x86_64 emulado, sin red predeterminada, se usó una sola
instalación de la APK debug en modo tableta. Se ejecutaron comandos de
`/system/bin/sh`, las utilidades nativas, el editor Rust de Nebula,
Git y Python. El ensayo local de H19 pasó, con el siguiente resultado.

| Paso | Resultado | Capturas |
|---|---|---|
| Dividir, editar y desconectar | El divisor pasó de 600 a 680 px. El contador avanzó de 22 a 26 sin actividad visible. Las shells 3105 y 3645 continuaron y el borrador seguía en memoria. | [Antes](draft.png) · [Después](reattached.png) |
| Consultar desde el otro panel | Código 17 en ambas terminales y la misma carpeta `repo`. La interfaz midió 27 ms para el comando y el lanzador midió 6 ms para la tarea. | [Resultado](exit17.png) |
| Cambiar a una pestaña privada | Salida 19. Los dos marcadores sintéticos no aparecieron en el árbol accesible ni en los 12 archivos inspeccionados tras detener la app. | [Cobertura y límites](../JOURNEY.md) |
| Forzar la detención | Se ofrecieron dos shells nuevas. Se recuperaron `clock` y `repo` con PID 5023 y 5033. El divisor volvió a 680 px. | [Aviso](force-stop-warning.png) · [Restauración](force-stop-restored.png) |
| Reiniciar Android | Cambió el [identificador de arranque](reboot.txt). Se abrieron los PID 2751 y 2754. Los dos archivos de control mantuvieron una sola línea cada uno tras las dos recuperaciones. | [Aviso](reboot-warning.png) · [Restauración](reboot-restored.png) |
| Comprobar el código | Git confirmó el archivo recuperado. Los bytes extraídos de HEAD coincidieron y Python ejecutó la aserción con código 0. | [Prueba local](local-test.png) |

En [Linux x86_64](linux.txt) se probaron por separado 500 tareas,
170 consultas, el intercambio de un proyecto de cuatro paneles y
100 reconexiones a una shell con su PID original.

La [ejecución completa](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51976939986)
tuvo fallos ajenos al recorrido. En la primera lectura de reposo, Android
devolvió un árbol de accesibilidad nulo. En la prueba de capacidad, el
lanzador de Android dejó de responder. Esta evidencia corresponde solo al
recorrido local y a los ensayos de Linux. H19 sigue abierto.
