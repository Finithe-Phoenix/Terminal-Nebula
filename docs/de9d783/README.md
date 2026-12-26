# Nebula 0.4.8-history · Piloto interno

[Revisión de9d783](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/de9d783)
· [13 trabajos correctos](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51897517522)
· [Inspección de los binarios](abis.txt)

APK de depuración, código de versión 17. SHA-256
`8634f78ffe69d7742ff9ebb3943b536b7749f379c1d100bf51747d64114be019`.
No uses información de producción. Comprueba una [copia](../BACKUPS.md)
antes de cambiar de versión. Se compiló para ARM64 y x86_64. Las pruebas
de Android en esta revisión se ejecutaron en emuladores x86_64.

| Ensayo | Android 10 | Android 15 |
|---|---|---|
| Buscar en 100 000 líneas | [Registro](history-29.txt) · [Captura](match-29.png) | [Registro](history-35.txt) · [Captura](match-35.png) |
| Veinte sesiones y reconexión | [Registro](twenty-29.txt) | [Registro](twenty-35.txt) |
| Restaurar las veinte carpetas sin repetir comandos | [Registro](restore-29.txt) | [Registro](restore-35.txt) |

Ambas versiones encontraron la marca inicial tras imprimir 100 000 números.
El desplazamiento fue de 99 972 y 99 974 filas. Se verificaron las filas 500 y
501 al reconectar, el regreso al final y el mismo PID. La instrumentación
observó el resultado a los 232 y 143 ms, respectivamente, con sondeos cada
60 ms. El PSS del proceso pasó de 36 747 a 43 129 KiB y de 45 651 a 63 760
KiB entre la salida completa y la búsqueda. Son lecturas individuales.
La [comparación en Linux](../PERFORMANCE.md) corresponde al mismo núcleo Rust.

El [menú corregido](session-controls.png) muestra **Detener sesiones** por
encima del teclado en 320 × 640. La [prueba general](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51897517522/job/160454961076)
verificó que el servicio desapareciera al confirmar. La [revisión anterior](../a072813/README.md)
documenta cómo reproducir la búsqueda y el problema de visibilidad que se corrigió.

En el [ensayo de dibujo en Android 15](performance.txt), el p95 con caché
fue de 66,09 ms para el eco y 101,35 ms para el cambio de sesión. Sin caché
fue de 42,05 y 84,84 ms. El ahorro en segmentos registrados no se tradujo en
mejores tiempos en esta ejecución. Se superan los objetivos de 16 y 50 ms.
El [muestreo de ADB](collector-smoke.json) solo verifica el acceso a los
contadores. Quedan pendientes la [prueba física](../PRUEBA-ARM64.md), la
presión de memoria, la energía y la temperatura antes de cerrar H18.
