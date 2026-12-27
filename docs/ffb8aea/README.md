# Estado entre terminales · Nebula 0.4.30

[Revisión ffb8aea](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/ffb8aeafe1761eb2a4bc3ff8a63db9a9a1050672)
· [Actions 52057405725](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/52057405725)
· [25 trabajos correctos](ci.json) · [Resultados y sumas](summary.json)

En los tres emuladores x86_64 se ejecutó [estado.sh](../../examples/estado.sh).
El primer intento terminó con código 0. Durante el segundo, un proceso
independiente vio `running` y salida nula. Una vez guardado el código 17,
otra consulta produjo exactamente el mismo JSON y se verificó una sola
escritura de la marca de prueba.

| Pantalla | Durante la ejecución | Al terminar | Segunda lectura |
|---|---|---|---|
| [Teléfono Android 10](phone29/status.png) | [En curso](phone29/status-activa.json) | [17](phone29/status-final.json) | [Reinicio](phone29/status-phone-reboot.json) |
| [Teléfono Android 15](phone/status.png) | [En curso](phone/status-activa.json) | [17](phone/status-final.json) | [Otra pestaña](phone/status-phone-tab-2.json) |
| [Tableta Android 15](tablet/status.png) | [En curso](tablet/status-activa.json) | [17](tablet/status-final.json) | [Otra pestaña](tablet/status-tablet-tab-2.json) |

El trabajo de copias entre emuladores pasó en el segundo intento. El
primero perdió la captura de accesibilidad de Android al elegir el documento.

## Veinte proyectos en Linux x86_64

El [ensayo de diez minutos](concurrent.py) lanzó veinte comandos por ronda,
con una consulta conjunta desde otra CLI. Se terminaron dos supervisores
por ronda con sus hijos activos. Las [21 rondas](concurrent.jsonl)
registraron 420 ejecuciones, 378 resultados confirmados y 42 sin confirmar.
Los 420 comandos escribieron una vez cada uno y SQLite pasó su comprobación
de integridad. La lectura de las veinte tareas, incluido el arranque de la CLI
y el análisis JSON, tardó 2,807 ms de mediana, 5,697 ms p95 y 29,651 ms
de máximo. Son 21 observaciones en este anfitrión.

Para repetirlo en un Linux de pruebas usa
`python3 docs/ffb8aea/concurrent.py /ruta/a/neb` con la CLI de esta revisión.
El ensayo usa un directorio temporal y solo interrumpe sus propios procesos.
La [prueba breve](../../tests/task_status.py) también pasó en Linux ARM64.
Siguen pendientes el hardware Android ARM64 y las ocho horas completas.
