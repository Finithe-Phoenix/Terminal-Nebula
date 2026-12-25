# Piloto de sesiones y tareas · 463079d

[Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/463079d3ced31e66d3fb0c67b318af999ed85586) · [Cuatro trabajos correctos en GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51835783412) · [Prueba física pendiente](../PRUEBA-ARM64.md)

La misma APK de depuración se instaló en dos emuladores x86_64. El SHA-256
de `app-debug.apk` en el artefacto `nebula-terminal` de esta ejecución es
`d88e2705a2d99a364d296c36d99b0e49393794ab036802597488b6938a059724`.
Las compilaciones posteriores pueden tener una firma de depuración diferente.

| Entorno | Comprobación | Resultado |
|---|---|---|
| Android 10, API 29 | Ejecutar `neb` desde la terminal de la app, cambiar de directorio y consultar el resultado de una búsqueda sin coincidencias | [Estado 1, directorio y salida TASK](android10.png). Servicio activo y salida de shell 17 |
| Android 15, API 35 | Repetir la prueba de la misma herramienta | [Tarea ejecutada](tools.png). Entrada UTF-8, pegado con confirmación, Ctrl+C/D, rotación y 20/20 ciclos de diagnóstico correctos |
| Android 15, API 35 | Ir a Inicio, volver, desconectar la actividad, suspender y reactivar pantalla, abrir de nuevo | [Primera shell 2572](reattached.png) con salida pendiente y directorio conservado. [Segunda shell 4563](second.png) con estado independiente. `mWakefulness=Asleep` durante la prueba |
| Android 15, API 35 | Forzar detención con una shell viva, abrir la aplicación y elegir una shell nueva | [Aviso de interrupción](interrupted.png). [Nuevo PID 5582 y lectura del proyecto](recovered.png). Sin restauración automática de los procesos anteriores |
| Android 15, API 35 | Salir de la última shell, iniciar otra y detener mediante la notificación. Probar además la parada desde el menú | Notificación retirada y servicio detenido. Registros de fallos vacíos en ambos emuladores |
| ARM64 | Inspección del APK | Biblioteca Rust JNI y ejecutable PIE para Android 10+, cargador `/system/bin/linker64`, segmentos alineados a 16 KiB. Sin ejecución en hardware físico |

La versión probada guarda el último resultado de cada tarea con nombre de
`neb run`. H08 se ocupa de recuperar la distribución y el directorio de cada
shell después de perder el proceso. H09 ampliará el registro a comandos de
shell compatibles. La validación de batería, fabricantes, firma estable,
actualización y recuperación en producción sigue pendiente.
