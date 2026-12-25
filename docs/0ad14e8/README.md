# H09 · Estado por comando y registro opcional

[Código 0ad14e8](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/0ad14e84daff12c301655a8cb0580a14b1351cc7) · [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51842371718) · [Guía de uso y límites](../COMMANDS.md)

La APK de depuración de esta ejecución tiene SHA-256
`528ea93436fab6efa77151a632c4b5a48fcd6a8c92d3e550d2b4e43bfe5610d4`.
Los cuatro trabajos pasaron. La misma APK se instaló en dos emuladores
x86_64. Las cifras de duración de las capturas corresponden a comandos
concretos. Las mediciones comparables de rendimiento pertenecen a H18.

| Prueba | Resultado |
|---|---|
| Android 10, API 29 | [Código y tiempo](android10.png) al ejecutar comandos directos. Se comprobó también la restauración después de reiniciar el emulador |
| Android 15, API 35 | La consulta sin coincidencias devolvió 1. El comando posterior devolvió [0 en 31 ms](tools.png). Al interrumpir sleep con Ctrl+C se mostró [130 en 3010 ms](interrupt-status.png) |
| Android 15, historial | La [instrumentación](input-test.txt) comprobó una tubería, estado 17, dos líneas entre comillas, Ctrl+C, búsqueda, filtro de errores, favorito y borrado. La terminación de la shell por señal 9 se distinguió del estado 130 |
| Android 15, privacidad | Se comprobó que las pestañas normales y privadas no guardaran comandos. La privada se excluyó de la disposición de SQLite, marcó su ventana como protegida y ocultó la salida al árbol de accesibilidad |
| Comandos consecutivos | Una versión anterior podía mantener el resultado previo ante dos envíos rápidos. La prueba de regresión de Rust comprobó dos eventos y la de Android 15 pegó `true` y `false` juntos, con resultado final 1 |
| Linux | Prueba adicional con mksh R59 en PTY local, con tubería, líneas múltiples, conservación de `$?`, Ctrl+C y salida explícita 130. Prueba de carga SQLite y 100 reconexiones con el binario de Actions |
| Android ARM64 | Se inspeccionaron el ejecutable PIE, el símbolo JNI de eventos y la alineación de 16 KiB. Queda pendiente la [prueba física](../PRUEBA-ARM64.md) |

Ambos registros de fallos de emulador quedaron vacíos. La prueba de privacidad
usa datos ficticios y verifica el comportamiento de Nebula. No demuestra
aislamiento de procesos, borrado forense ni control de archivos escritos por
otros programas. Las pantallas protegidas no se adjuntan como capturas.
