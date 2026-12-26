# Ajustar la terminal en teléfono y tableta

Abre el engranaje **Apariencia** o pulsa **Ctrl + ,**. La muestra usa dos
líneas de ejemplo. **Guardar** aplica los cambios a las pestañas y los
conserva en el dispositivo. **Cancelar** descarta el borrador.
**Restablecer ajustes** vuelve a los valores iniciales al guardar.

## Lectura

- Elige violeta, azul, verde o AMOLED. El tema cambia los colores por defecto.
  Los programas que eligen un color ANSI o RGB concreto lo conservan, incluso
  si coincide con el color predeterminado del tema anterior.
- Elige la fuente monoespaciada del sistema o Noto Sans Mono Regular, incluida
  bajo [SIL Open Font License 1.1](../android/app/src/main/assets/NotoSansMono-OFL.txt).
  El tamaño va de 10 a 26 sp, con 14 sp de inicio. El interlineado va del
  100 al 160 %, con 120 % de inicio. Se aplica la escala de texto de Android.
- Si falta altura al abrir el teclado, Nebula reduce los controles visibles.
  Cierra el teclado para recuperarlos. En espacios mínimos, se reduce la
  fuente para conservar al menos dos filas y veinte columnas. El terminal
  comunica sus dimensiones a las shells. Compruébalo con `stty size`.
- **Pantalla completa** oculta las barras del sistema. Desliza desde el borde
  para verlas temporalmente. La barra del teclado virtual la gestiona Android.

## Teclas, gestos y ratón

En **Barra de teclas** toca una tecla para quitarla. Tócala de nuevo para
añadirla al final de la lista. La barra se desplaza horizontalmente. Las
acciones son predefinidas y se conserva al menos una. Por ejemplo, para usar
tuberías con frecuencia conserva **|** y mueve otras teclas detrás de ella.
**^C** interrumpe, **^D** puede cerrar la shell y **^Z** suspende la tarea
si la shell lo admite. **Pegar** pide confirmación.

| Acción | Control |
|---|---|
| Abrir el teclado | Tocar la terminal o añadir la tecla IME |
| Recorrer el historial de salida | Arrastre vertical o rueda del ratón |
| Volver al final | Tocar el estado cuando indica Historial |
| Cambiar tamaño | Pellizco, Ctrl + rueda, Ctrl + signo más o menos, teclas A+ y A− |
| Volver a 14 sp | Ctrl + 0 |
| Nueva pestaña | Ctrl + Mayús + T |
| Buscar pestaña por número o nombre | Ctrl + Mayús + K |
| Buscar en la salida de la pestaña local | Ctrl + Mayús + G |
| Pestaña siguiente o anterior | Ctrl + Tab o Ctrl + Mayús + Tab |
| Seleccionar salida visible | Pulsación prolongada, botón derecho o Ctrl + Mayús + C |
| Pegar | Ctrl + Mayús + V |
| Alternar pantalla completa | F11 |

Estos atajos los gestiona la aplicación. La rueda desplaza el historial
local. El envío de eventos de ratón a aplicaciones de pantalla completa
queda fuera de esta prueba.

## Accesibilidad y privacidad

La terminal ofrece acciones para ampliar o reducir texto y desplazarse por
páginas. En pestañas normales anuncia los cambios del estado y expone el
texto visible a los servicios de accesibilidad autorizados. La pestaña
privada se identifica como «Terminal privada» y omite la salida y la acción
de copiar. Sigue siendo importante usar un teclado y servicios de confianza.
Consulta los [límites del modo privado](COMMANDS.md).

Las pruebas automáticas miden el contraste de los colores de la interfaz.
Una herramienta que imprime colores propios puede reducir el contraste. La
[prueba física](PRUEBA-ARM64.md) incluye el recorrido con TalkBack, el foco
del teclado externo y el comportamiento del teclado del fabricante.
