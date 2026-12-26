# Estado y registro de comandos en Android

La barra inferior indica el resultado del último comando y su duración. Pulsa
la barra para consultar la carpeta de inicio. **Registro** abre el buscador de
comandos y permite crear pestañas con distintas reglas de almacenamiento.

| Tipo de pestaña | Cómo abrirla | Qué conserva Nebula |
|---|---|---|
| Normal | **＋** | Estado en pantalla y disposición recuperable, sin guardar el texto de cada comando |
| Con historial | **Registro → + Con historial → Abrir** | Comandos y argumentos que la shell comunica, carpeta, hora, duración y resultado |
| Privada | **Registro → + Privada** | Terminal activa en memoria. Queda fuera del registro y de la recuperación de pestañas |

La opción de guardar comandos requiere confirmación para **cada pestaña nueva**.
Si recuperas la disposición después de una detención, las shells nuevas se
abren en modo normal. Al volver a un servicio que sigue vivo, cada pestaña
conserva su modo. Los indicadores **Hist** y **Priv** identifican la modalidad.

## Probar el registro

En una pestaña con historial, escribe cada ejemplo por separado. No uses
contraseñas, claves ni datos de producción.

```sh
echo nebula | tr a-z A-Z
sh -c 'exit 17'
echo 'primera
segunda'
sleep 30
```

Interrumpe `sleep` con **^C**. La tubería debe producir `NEBULA`. El segundo
ejemplo termina con estado 17 y la shell principal sigue abierta. Las dos
líneas entre comillas forman una sola orden. Comprueba el resultado de
`sleep` en la barra.

- **Errores** muestra códigos mayores que cero, incluidas interrupciones.
  **Todos** incluye también los éxitos. El buscador filtra por texto o ruta.
- Toca una estrella para añadir o quitar un favorito. Toca el texto de una
  fila para ver la orden completa, la carpeta y la hora de inicio y fin.
  No se ejecuta nada al abrir una fila.
- **Eliminar** en el detalle quita esa entrada. **Borrar** en el registro
  solicita confirmación y borra también los favoritos. Cierra las pestañas
  con historial para evitar que guarden comandos posteriores.

## Qué mide la integración

La app configura `PS1` de la shell interactiva Android compatible con `mksh`.
Antes de mostrar el siguiente prompt, el intérprete escribe el valor de `$?`
y el número de historial en una tubería separada del PTY. Solo en el modo
con historial pide a `fc -l` la entrada de ese número. Nebula no reconstruye
las órdenes a partir de pulsaciones, salida de pantalla ni respuestas a
preguntas de programas. La vista del registro no ejecuta el texto recibido.

- El reloj monotónico mide desde el envío de la primera línea al PTY hasta
  que vuelve el prompt. Incluye el tiempo que tardas en completar una orden
  multilínea y la espera de entradas interactivas. La hora final se calcula
  sumando la duración a la hora inicial. No es una medición del uso de CPU.
- Se muestra el estado de la orden completa según la shell. En una tubería
  suele ser el del último programa. Los trabajos iniciados con `&` pueden
  seguir activos cuando vuelve el prompt.
- Solo se indica una señal si el sistema la confirma al esperar al proceso.
  El código 130 tras Ctrl+C también puede proceder de una salida explícita
  con ese número. El estado de un proceso interno de una tubería no siempre
  se puede conocer.
- Si faltan eventos, la barra puede mostrar resultado desconocido. Al pegar
  varias órdenes de una vez podrían faltar tiempos y rutas individuales.
  Si la shell omite duplicados, no proporciona la entrada, cambia el formato
  de historial o la orden supera el límite de 8 KiB por evento, puede faltar
  la entrada en el registro. No se reutiliza el texto de la orden previa.
- Cambiar `PS1`, cerrar o reutilizar el descriptor 9 o abrir una shell
  anidada puede interrumpir la integración. Los programas del mismo usuario
  pueden escribir en ese descriptor. El registro es una ayuda de trabajo,
  sin garantías de auditoría ni de autenticidad.

## Privacidad y límites

El historial es local, en `databases/commands.db`. Guarda los últimos 500
comandos normales del registro y hasta 100 favoritos. Puede contener argumentos
y rutas sensibles. No guarda la salida de los programas. El borrado es lógico
y no garantiza la eliminación forense de páginas antiguas de SQLite.

Nebula no solicita a `fc` el texto de comandos normales o privados. Configura
`HISTFILE=/dev/null` en las shells de la app. El propio intérprete aún puede
recordar entradas en memoria para la flecha arriba hasta que se cierre. Las
shells anidadas, el teclado y otras herramientas pueden usar sus propios
historiales. En la CLI de Linux siguen vigentes las reglas de la shell elegida,
incluidos `HISTFILE` y los archivos de configuración de Bash o Zsh.

**Buscar en salida** recorre las filas de la terminal activa, incluso
en pestañas normales con registro desactivado. No guarda consultas en
el registro de órdenes. Consulta los [límites de la salida en memoria](EMULATION.md).

La pestaña privada omite la recuperación de directorios, desactiva el selector
de copia, oculta el contenido del terminal al árbol de accesibilidad y pide a
Android proteger la ventana contra capturas. El registro también usa una
ventana protegida. La CLI integrada rechaza tareas persistentes en una pestaña
privada. No se aíslan los archivos ni los procesos del mismo usuario. Las
redirecciones y los programas aún pueden escribir en disco o cambiar el
entorno. Para terminar la sesión privada usa **Cerrar pestaña** o **Detener
sesiones**. Desconectar mantiene la shell y su pantalla en memoria.

## Pruebas

Con `mksh` en PATH, ejecuta `cargo test --locked real_mksh -- --ignored` para
ejercitar el protocolo en una pseudoterminal Linux. La instrumentación de la
APK prueba el historial desde los controles de Android, incluyendo la búsqueda,
los favoritos, el modo privado, el borrado y el manejo de señales. La guía de
[Android](ANDROID.md) describe la compilación y el uso de un emulador desechable.
