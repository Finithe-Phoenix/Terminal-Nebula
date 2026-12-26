# Piloto 0.4.7-history · Buscar en una salida de 100 000 líneas

[Revisión a072813](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/a072813) · [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51894741284) · [Guía de uso](../ANDROID.md) · [Límites y privacidad](../EMULATION.md)

La APK de depuración tiene código de versión 16 y SHA-256
`1d2f53af48cc2ddd786b755eb6b48c74b08841d6f629b52fc6a6a3dec79aa724`.
Se inspeccionaron [ambas arquitecturas](abis.txt). Las pruebas de Android
se ejecutaron en emuladores x86_64. La [validación física ARM64](../PRUEBA-ARM64.md)
sigue pendiente. Haz una [copia externa](../BACKUPS.md) antes de cambiar
de piloto. Distintas compilaciones de depuración pueden usar firmas incompatibles.

## Repetir el ejercicio

En una pestaña normal, ejecuta la siguiente línea y anota el número de
proceso que aparece al final.

```sh
echo inicio-$$; seq 1 100000; echo fin-$$
```

Pulsa **Ctrl + Mayús + G** o **⋮ → Buscar en salida**. Busca `inicio-`
seguido del número que acabas de ver. Con **Anterior** se muestra la fila
de la marca resaltada. Avanza a la fila 500. Desconecta la interfaz y
vuelve a abrir Nebula. Comprueba que el desplazamiento se conservó.
Toca la barra de estado y ejecuta `echo $$` para verificar el mismo PID.

| Android 10 | Android 15 |
|---|---|
| ![Resultado en Android 10](match-29.png) | ![Resultado en Android 15](match-35.png) |
| [Registro de la prueba](history-29.txt) · [Trabajo API 29](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51894741284/job/160446066909) | [Registro de la prueba](history-35.txt) · [Trabajo API 35](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51894741284/job/160446066989) |

El ensayo de instrumentación abrió el diálogo con un evento de teclado,
envió la consulta desde el campo de búsqueda y verificó la marca con el
PID expandido por la shell. Después de avanzar 500 filas y volver a abrir
la actividad, comprobó las líneas 500 y 501, el regreso al final mediante
la barra de estado y el mismo número de proceso. Las filas visibles al
final de la ejecución explican que el desplazamiento sea inferior a 100 000.

| Lectura en la app de depuración | Android 10 | Android 15 |
|---|---:|---:|
| Desplazamiento hasta la marca | 99 972 | 99 974 |
| PSS al abrir una shell, KiB | 49 754 | 42 536 |
| PSS tras la salida, KiB | 54 463 | 44 777 |
| PSS con la búsqueda, KiB | 65 440 | 62 943 |
| Orden hasta detectar el prompt, ms | 464 | 709 |
| Envío del diálogo hasta detectar el resultado, ms | 173 | 217 |

Son lecturas individuales. La instrumentación revisa el estado cada
60 ms e incluye el cambio de foco del diálogo. Falta medir la presentación
del cuadro en pantalla. Los valores de PSS corresponden al proceso completo
de la app e incluyen la instrumentación, sin sumar los procesos hijos.
La primera búsqueda recorre las 2 000 filas recientes con formato y puede
ampliar sus celdas al ancho de pantalla. El aumento de PSS merece otra
medición bajo presión antes de cerrar H18.

El [ensayo de Linux](../PERFORMANCE.md) conserva las muestras antes y después.
La [prueba de 20 shells](../8779f2d/README.md) y la de historial largo
son cargas separadas. El límite de texto por pestaña puede descartar antes
las filas antiguas si las líneas ocupan muchos bytes.

## Incidencia en teléfono pequeño

El [ensayo general de Android 15](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51894741284/job/160449876595)
reveló que el menú ampliado dejaba **Detener sesiones** fuera de la
zona visible con el teclado abierto en 320 × 640. La captura
[antes de la corrección](menu-320.png) muestra el último estado.
Para ensayos de equipo usa como mínimo el piloto 0.4.8-history, código
17. El menú se abre en una ventana desplazable que oculta el teclado.
La comprobación de parada sigue exigiendo que se muestre la acción
y que el servicio desaparezca después de confirmar. El artefacto
`emulator-evidence` incluye la captura `session-controls.png`.
