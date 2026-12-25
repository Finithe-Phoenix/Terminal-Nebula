# H10 · Diseño y accesibilidad

[Código c5993c5](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/c5993c5993f63f6b300e74a5d66ade63c63eb58a) · [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51849611060) · [Controles y atajos](../APPEARANCE.md)

APK de depuración 0.2.0-appearance, versión 7. SHA-256
`d1a2c80100f4ac94bf2c7f9effafb3cf57514c2e1be8e4db6a647d585e98e4b7`.

Los cinco trabajos pasaron. Los tres emuladores instalaron la misma APK y
los tres registros de fallos quedaron vacíos.

## Tableta y teléfono

| Entorno x86_64 | Resultados |
|---|---|
| Android 15, tableta virtual 1200 × 840, texto al 130 % | Se guardaron el tema verde y Noto Sans Mono, se desconectó la interfaz y se recuperaron las preferencias y el mismo PID. Se ejecutaron `uname -sm`, una tubería y `neb run api`. [Ajustes](appearance.png) · [Terminal](development.png) · [Con teclado](keyboard.png) · [Instrumentación](tablet.txt) |
| Android 15, TalkBack | Se activó el servicio de Google con exploración táctil en el emulador de tableta. Se trasladó el foco de accesibilidad del engranaje a la terminal y al estado de `false`, código 1. El foco de escritura siguió en la terminal. [Versión y prueba](talkback.txt) |
| Android 15, teléfono 320 × 640 | Se comprobó que el borde de la terminal y el cursor quedaran sobre el teclado tras imprimir 60 líneas y ampliar el texto. [Instrumentación](phone.txt) · [Vertical](terminal.png) · [Horizontal](landscape.png) |
| Android 10, teléfono | Se ejecutaron redirecciones, tareas y recuperación tras reiniciar el emulador. [Captura](android10.png) |

La instrumentación de Android 15 comprueba que cancelar descarte los ajustes,
que guardar conserve la fuente y el orden elegido para las teclas y que se
puedan restablecer. Comprueba las acciones de zoom por accesibilidad, un
evento de ratón con Ctrl, los atajos de tamaño y el cambio de preferencia
de pantalla completa. La barra permite combinar acciones predefinidas.

Cada paleta se probó con cinco colores de texto contra cuatro fondos.
La relación mínima calculada entre las 80 combinaciones fue 5,63 a 1 o
superior. El umbral automático es 4,5 a 1. El test de Rust distingue colores
predeterminados, RGB explícito y vídeo inverso. Las aplicaciones de terminal
pueden seleccionar sus propios colores.

## Entrada y tiempos de espera

Al revisar la salida en la tableta se detectó que la llamada a `poll` de
Rust esperaba dos descriptores de los tres disponibles. El canal de aviso
de teclas podía quedar pendiente hasta un segundo. El test
`cargo test --locked idle_pty_wakes_on_android_input_pipe` falló antes del
arreglo con 3,003 s para tres esperas sobre una tubería ya señalizada.
Tras el cambio, las tres esperas juntas quedaron por debajo de 500 ms y
el test local completo duró 0,10 s, incluida la preparación de la shell.
El lector de Kotlin conserva la responsabilidad de consumir ese aviso.
Esta prueba detecta el timeout y deja la latencia de extremo a extremo para H18.

## Cambio de pestaña

Una prueba anterior recibió `t result` al enviar `cat result` inmediatamente
después de cambiar de pestaña. Ahora se selecciona la shell al soltar el
dedo y se conservan los botones medidos. El test `NEBULA_TAB_KEYS_OK` alternó
diez veces entre dos pestañas en un único turno de la interfaz. Inyectó una
tecla después de cada toque sin esperar al siguiente dibujo. Llegaron cinco
letras X minúsculas a la shell normal y cinco Y minúsculas a la privada.
La salida de esta última siguió oculta a accesibilidad. La prueba externa
de recuperación leyó el archivo esperado tras volver a la tercera pestaña.

## Límites

Las pruebas de foco usan el servicio real y acciones programáticas. Quedan
pendientes la revisión humana de la locución y los gestos, y las pruebas
con teclado, ratón y dispositivo ARM64 físicos de la [ficha H06](../PRUEBA-ARM64.md).
El núcleo y la CLI de ARM64 se inspeccionaron como ELF para Android 29 con
alineación de 16 KiB. La versión de evaluación usa firma de depuración.
