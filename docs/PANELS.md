# Paneles de Nebula

Desde 0.4.19 se crea una vista de terminal al arrancar. Cambiar entre
pestañas sin dividir la pantalla reutiliza esa vista. La primera división
crea las vistas adicionales necesarias, hasta cuatro. Si vuelves a una
sola vista se conservan las demás para la siguiente división mientras
continúe la misma actividad. Cada pestaña mantiene su propio proceso y
su historial de pantalla al cambiar de vista.

Abre **Paneles** en la cabecera. En pantallas pequeñas aparece como **◫**.
También puedes pulsar **Ctrl + Mayús + P**. Hay hasta 20 pestañas por
servicio y cuatro paneles visibles a la vez. Una pestaña puede contener una shell
local o una [conexión SSH](SSH.md).

Desde 0.4.24, al salir de un panel se invalida su conexión anterior con
el teclado en pantalla. Si vuelves inmediatamente al mismo panel, la
terminal pide una conexión nueva. Así se evita que lleguen tarde texto,
borrados, Intro, eventos de tecla o solicitudes de pegado de la conexión
antigua. Cerrar explícitamente una conexión también la invalida. La
shell y su contenido se conservan.

Para comprobarlo en una tableta, deja visibles una terminal normal y otra
privada. Con datos de prueba, cambia rápidamente de una a otra con
**Ctrl + Mayús + 1** y **Ctrl + Mayús + 2**. Vuelve a la inicial, abre
el teclado en pantalla y escribe `echo prueba`. Verifica que la orden
aparezca una sola vez y solo en el panel seleccionado. Comprueba también
el borrado y repite después de girar la pantalla. El [ensayo automático](../android/app/src/androidTest/kotlin/dev/nebula/terminal/InputProbe.kt)
conserva las conexiones antiguas para intentar usarlas tras volver al panel.

## Cambiar de sesión sin recorrer toda la barra

Abre **Paneles → Buscar pestaña** o pulsa **Ctrl + Mayús + K**. El contador
muestra las plazas ocupadas. Escribe parte del nombre de una pestaña o su
número, por ejemplo `#12`. Toca el resultado o pulsa Intro para elegir la
primera coincidencia. El número identifica la sesión y permanece estable
aunque cierres pestañas anteriores. Para rotar en orden usa **Ctrl + Tab**
o **Ctrl + Mayús + Tab**.

El buscador muestra un resumen al abrirse. Marca la pestaña actual y las
que tienen actividad pendiente. Las privadas aparecen por número y con
la etiqueta «Privada». La búsqueda omite los comandos y el contenido de
las terminales. La consulta permanece en el diálogo hasta cerrarlo.

Las pestañas ocultas, privadas, SSH y terminadas ocupan plaza. Al llegar
a 20, la app conserva las sesiones existentes. Cierra una desde
**⋮ → Cerrar pestaña** para liberar espacio. Un proyecto de cuatro
paneles necesita cuatro plazas libres. Guardar archivos y terminar
procesos antes de cerrar una shell evita perder trabajo.

El límite de la app es independiente de los límites de procesos y memoria
del dispositivo. Android o el fabricante pueden detener tareas antes de
alcanzarlo. Una compilación o un script pueden iniciar varios procesos.
Los historiales de salida de muchas shells activas aumentan el consumo
de memoria. Consulta el [protocolo de medición](PERFORMANCE.md).

## Preparar un proyecto

1. En la primera pestaña abre **Renombrar pestaña**, escribe `Backend` y
   pulsa **Guardar**. El nombre admite hasta 24 letras, números, espacios,
   puntos, guiones y guiones bajos. Déjalo vacío para volver al nombre
   automático.
2. Selecciona **Dos columnas**, **Dos filas** o **Cuadrícula 2 × 2**.
   Nebula utiliza las pestañas existentes y abre shells normales en HOME si
   hacen falta. Una pestaña terminada conserva su salida hasta que la cierres.
3. Toca un panel o pulsa **Ctrl + Mayús + 1** a **4**. El número se lee de
   izquierda a derecha y de arriba abajo. El contorno de color, el cursor
   y la pestaña seleccionada identifican el destino del teclado. Las teclas
   adicionales y el estado inferior también corresponden a ese panel.
4. Arrastra un divisor o tócalo para alternar las proporciones. El reparto se
   limita al intervalo de 25 a 75 % y se ajusta al espacio disponible. Usa
   **Centrar divisores** para regresar a partes iguales. Si el teclado deja
   muy poca altura, la vista se concentra temporalmente en la shell activa.
5. Usa **Ocultar panel** para dejar la shell en una pestaña o **Solo esta
   pestaña** para concentrarte en una tarea. El proceso sigue ejecutándose
   mientras viva el servicio. **Añadir** incorpora una pestaña oculta si
   hay espacio. Tocar directamente una pestaña oculta sustituye el panel
   activo y conserva la shell anterior.

Un punto junto a la pestaña indica actividad pendiente de revisar. Se activa
al recibir bytes de la shell en segundo plano y se borra al volver
a la pestaña. La marca «Fin» indica que la shell terminó. Para terminar
deliberadamente una shell, usa **Opciones → Cerrar pestaña**.

## Comprobar los procesos

En cada panel ejecuta estas dos líneas. El número de proceso debe ser
distinto y las dimensiones pueden cambiar al arrastrar los divisores.

```sh
echo $$
stty size
```

En el cuarto panel ejecuta `sleep 15; echo listo-$$`, ocúltalo y vuelve a
añadirlo. El número junto a `listo` debe coincidir con el anterior. Elige
**Desconectar** y vuelve a abrir la aplicación. Mientras el servicio esté
activo se conservarán la distribución y los mismos procesos.

## Privacidad y recuperación

Si una pestaña privada ocupa un panel, toda la ventana queda protegida
contra capturas aunque el foco pase a otro panel. La pestaña privada omite
su salida en accesibilidad, el indicador de actividad y la recuperación.
Las pestañas comparten los permisos y los archivos de la app. Para trabajar
con datos sensibles lee los [límites del modo privado](COMMANDS.md).

Si Android termina el servicio, **Restaurar** reconstruye las pestañas
interrumpidas que se pudieron guardar, con nombres y divisores, y abre
shells nuevas en las carpetas disponibles. Se descartan las pestañas que
ya habían terminado. Los comandos anteriores no se repiten. Consulta la
[política de recuperación](RECOVERY.md).
