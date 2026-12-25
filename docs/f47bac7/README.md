# H11 · Cuatro terminales por ventana

[Código f47bac7](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/f47bac78b09d742289f25afdadafd77c3af2773a) · [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51856944727) · [Guía de uso](../PANELS.md)

APK de depuración 0.3.0-panels, versión 8. SHA-256
`164b5c125836641ae9341dab64aafb4bddbc8c07ab1aeb1583a383763e8b1c4a`. Los cinco trabajos
pasaron. Los tres emuladores x86_64 usaron la misma APK. El núcleo y la
CLI de ARM64 se compilaron e inspeccionaron con alineación de 16 KiB.

![Cuadrícula de cuatro procesos independientes](panels.png)

## Resultados en Android 15

| Prueba | Resultado |
|---|---|
| Columnas, filas y cuadrícula | El test comparó las coordenadas de cada terminal. Asignó nombres, ejecutó cuatro comandos y verificó cuatro PID distintos y un único foco de teclado |
| [Redimensionamiento](resized.png) | Se arrastraron los dos divisores. El primer panel informó 8 filas y 59 columnas. El cuarto informó 6 y 42. Las medidas proceden de `stty size` dentro de cada PTY |
| [Panel oculto](hidden.png) | La tarea de diez segundos terminó con el panel oculto. Se comprobó el punto de actividad y se recuperaron la salida y el PID original al añadir la pestaña |
| [Rotación](rotated-grid.png) | Se volvió a escribir en cada uno de los cuatro paneles con los mismos PID en la otra orientación |
| Reconexión | Tras salir por Desconectar, la cuadrícula volvió con el PID de la shell seleccionada |
| [Restauración](restored-grid.png) | Tras forzar la detención se aceptó Restaurar. Volvieron los cuatro nombres, la selección y las dimensiones. El panel activo abrió un proceso nuevo |
| [Ventana flotante](multiwindow.png) | Android confirmó una [tarea en modo freeform](window.txt). Los cuatro prompts quedaron visibles y respondieron de manera independiente |
| Foco y privacidad | La instrumentación rechazó una conexión de teclado obsoleta y alternó sin pausas entre una shell normal y otra privada. Con el panel privado visible, la ventana conservó la protección de capturas al enfocar la shell normal |
| SQLite | La migración de pestañas del esquema 1 al 2 conservó una fila de prueba y recuperó nombre, posición, orientación y divisores después de guardarlos |

[Mediciones de la cuadrícula](panels.txt) · [Instrumentación en tableta](tablet.txt) · [Teléfono](phone.txt) · [Teléfono en vertical](tabs.png) · [Android 10](android10.png)

## Pruebas complementarias

El [modelo de selección](../../tests/PanelModel.kt) recorrió 124 684
transiciones de una a seis pestañas y hasta cuatro paneles con Kotlin en
Linux. Para repetirlo desde la raíz con el compilador de Kotlin y Java 17
se usan estos comandos.

```sh
kotlinc android/app/src/main/kotlin/dev/nebula/terminal/Panels.kt tests/PanelModel.kt -include-runtime -d /tmp/nebula-panel-model.jar
java -jar /tmp/nebula-panel-model.jar
```

Una ejecución previa de la CLI encontró una base SQLite ocupada durante
`neb new`. Se introdujo una espera acotada con reapertura antes de iniciar
la tarea. Una prueba mantuvo un bloqueo exclusivo durante 480 ms y comprobó
que la orden escribiera exactamente una vez tras liberarlo. La prueba
de carga pasó con diez escritores, 500 tareas y 170 lecturas. El ejecutable
Linux del piloto conservó la misma shell durante 100 reconexiones.

## Límites de la prueba

La entrada de teclado se validó mediante eventos de Android e inyección con
ADB. Queda pendiente conectar un teclado físico a un dispositivo ARM64 y
repetir el recorrido de la [ficha de dispositivo](../PRUEBA-ARM64.md). En
paneles estrechos se ajusta el tamaño de letra a un mínimo de veinte columnas
cuando cabe. El editor de línea de mksh puede mostrar solo una parte de un
comando largo, con una marca en el borde. Los cuatro prompts y los resultados
quedaron visibles. Para leer líneas largas se puede elegir Solo esta pestaña.
