# Teclas y foco en cuatro paneles

[Revisión c4a2fe9](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/c4a2fe9984d718a8c5c20952de0f490f23ce52e8) · 0.4.26 · [Ejecución de Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51992283497) · [25 trabajos](ci.json) · [Artefactos](artifacts.json)

En Android 15 x86_64 se dejaron cuatro lectores de Python esperando al mismo tiempo. Se enfocaron los paneles en orden 2, 4, 1, 3 y se tocaron las teclas F2, F4, F1 y F3 de la barra. Cada lector devolvió los tres bytes correspondientes a su tecla.

![Barra de funciones y cuatro terminales con la salida hexadecimal](tablet/function-keys.png)

| Panel | Tecla | Hexadecimal |
|---|---|---|
| Backend | F1 | 1b 4f 50 |
| Pruebas | F2 | 1b 4f 51 |
| Logs | F3 | 1b 4f 52 |
| Docs | F4 | 1b 4f 53 |

Los [cuatro PID](tablet/panels.txt) se conservaron al girar la tableta emulada. Las pruebas de [teléfono](phone/input-test.txt) y [tableta](tablet/input-test.txt) completaron nueve pasos en el PTY. Se inyectaron eventos de teclado por software y se activó F11 desde la pantalla. La [matriz de la JVM](Matrix.kt) comprobó [352 secuencias](matrix.txt) del codificador. En [Linux ARM64](arm/runner.txt) la [CLI](arm/native.txt) pasó con cuatro PTY simultáneas, 100 reconexiones de una shell y 40 reconexiones durante la prueba de entrada.

En el primer intento del teléfono la prueba [agotó la espera del foco](err-phone/input-test.txt) tras cerrar el diálogo de apariencia. La [captura final](err-phone/final.png) muestra que Pixel Launcher dejó de responder. No se registró un bloqueo de Nebula. El trabajo se repitió sin cambiar la APK. La prueba de proyectos registró hasta [138 ms en teléfono](phone/workspace-test.txt) y [55 ms en tableta](tablet/workspace-test.txt) de espera del prompt. Estos tiempos corresponden al sondeo de la prueba.

## Comprobar los informes

~~~sh
for equipo in phone tablet; do
  python3 android/tools/check-input.py --mode keys --arch x86_64 docs/c4a2fe9/$equipo/keys.jsonl
  python3 android/tools/check-input.py --arch x86_64 docs/c4a2fe9/$equipo/input.jsonl
done
~~~

La [revisión de la APK](native-check.txt) incluyó ARM64 y x86_64. Las [firmas temporales](signing.txt) de dos ejecuciones distintas no coinciden. El [resumen](summary.json) incluye los ensayos de diez minutos en Android 10 y 15. Aún se necesitan el [teclado físico](../DOCTOR.md#teclas-especiales) y dispositivos Android ARM64.
