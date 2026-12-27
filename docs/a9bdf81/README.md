# Registro parcial de estabilidad en Linux · a9bdf81

La [ejecución 52009759747](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/52009759747)
terminó con [25 trabajos correctos](ci.json). El [inventario](platforms.json)
conserva las utilidades encontradas por plataforma.

Después se iniciaron dos ensayos locales independientes con el
[binario identificado por SHA-256](binary.txt) en Linux x86_64. El entorno
se interrumpió antes del cierre de ambos. Solo se cuentan muestras completas.

| Ensayo | Observación | Mediana | p95 | Máximo |
| --- | --- | ---: | ---: | ---: |
| [Diagnóstico](jornada.jsonl) cada minuto | 372 de 481 ciclos, 6 h 11 min | 56 ms | 69 ms | 124 ms |
| [Cuatro shells](workday.jsonl) cada diez minutos | 37 de 49 rondas, 6 h | 33 ms | 41 ms | 42 ms |

La segunda fila mide una ronda conjunta. Tras cuatro conexiones iniciales
se verificaron 144 reconexiones. El [ensayo](workday.py) comprueba los cuatro
PID, variable, carpeta, contenido de la ronda anterior y nueva escritura con
`neb linux cat`. Usa una marca diferente por conexión y confirma que las cuatro
shells quedan desconectadas de sus clientes.

Desde la raíz, `python3 docs/a9bdf81/verify_partial.py` verifica la cadencia,
los PID y las cantidades y reproduce [el resumen](partial.json). Comprueba
además que los validadores de jornada completa rechazan ambos registros.
[verify_day.py](verify_day.py) exige el cierre y las ocho horas completas.
Una nueva ejecución se debe guardar por separado. H19 sigue abierto y requiere
validación continua sobre Android ARM64 físico.
