# Proyectos de equipo

Un proyecto describe de una a cuatro terminales, sus carpetas, perfiles,
distribución y foco. Cada apertura crea shells nuevas. Para volver a un
proceso que sigue vivo usa **Desconectar** en Android o **Ctrl + ]** y
[session attach](SESSIONS.md) en Linux. Si Android detuvo el proceso, consulta
la [recuperación de pestañas](RECOVERY.md).

## Primer proyecto sin conexión

En una pestaña normal, ejecuta las líneas una a una desde el directorio personal.

```sh
cd "$HOME"
mkdir -p equipo/backend equipo/pruebas equipo/logs equipo/docs
neb workspace save Desarrollo equipo/backend equipo/pruebas equipo/logs equipo/docs
neb workspace list
neb workspace show Desarrollo
neb workspace export Desarrollo Desarrollo.toml
neb workspace open Desarrollo
```

En Android aparece la vista previa. Pulsa **Abrir proyecto**. Ejecuta
`pwd` y `echo $$` en cada panel. Cada uno debe mostrar su ruta y PID.
Hay seis plazas para pestañas, incluidas las ocultas. Un proyecto de cuatro
necesita cuatro libres. Ocultar un panel mantiene su shell. Termina las
tareas que ya no necesites antes de cerrar pestañas.

En Linux se crean sesiones independientes llamadas `Desarrollo-1` hasta
`Desarrollo-4`. Entra con `neb session attach Desarrollo-1`. Desconéctate con
**Ctrl + ]** para pasar a la siguiente. Si una sesión con ese nombre ya está
activa, la apertura falla. Consulta `neb session list` antes de reintentar.
La CLI conserva los datos de distribución para Android.

## Compartir una configuración

1. Abre **Paneles → Proyectos** o pulsa **Ctrl + Mayús + O**. En pantallas
   anchas también hay un botón **Proyectos**. **Guardar paneles actuales**
   toma las carpetas, nombres, perfiles, foco y divisores de los paneles
   visibles. Se necesitan pestañas activas y no privadas con títulos únicos.
   La configuración guardada desde la pantalla omite el historial y los
   comandos de arranque.
2. Selecciona el nombre y pulsa **Exportar TOML** para elegir el destino en
   Android. Elige un documento nuevo y vacío en Descargas o un proveedor
   que permita lectura, escritura y sincronización. Para compartir también
   el código, sigue la [guía de archivos](FILES.md). La CLI ofrece `neb workspace export NOMBRE ARCHIVO`. Sin destino,
   escribe en la salida estándar. Guarda la plantilla revisada en el repositorio
   de tu equipo. Las carpetas y su contenido se transfieren por separado.
3. En otro entorno prepara los mismos directorios relativos a `$HOME`. Usa
   **Proyectos → Importar TOML** o `neb workspace import Desarrollo.toml`.
   La importación valida y guarda una copia local con el nombre declarado.
   Para otra versión usa un nombre nuevo. Editar el archivo externo después de
   importarlo no modifica la copia guardada.
4. Abre el proyecto desde el menú o con `neb workspace open Desarrollo` en
   la terminal activa. Si el equipo comparte una [plantilla con comandos](../examples/Equipo.toml),
   importa ese archivo tras crear las carpetas del ejemplo y abre `Equipo`.
   Con autorización, el primer panel imprime su ruta y el segundo muestra
   `NEBULA`. Los otros dos quedan en espera.

## Qué permite un comando de arranque

Importar, previsualizar y restaurar pestañas nunca autorizan comandos.
**Abrir sin comandos** es la opción principal. Para ejecutarlos en Android
lee cada línea y elige **Autorizar comandos… → Ejecutar**. La solicitud
desde la CLI solo lleva el nombre a la interfaz. En Linux la apertura
normal omite los comandos. Para solicitar la revisión interactiva usa

```sh
neb workspace open Equipo --start
```

El programa muestra las órdenes en la terminal de control y requiere escribir
`EJECUTAR Equipo`. La autorización cubre una sola apertura. Se compara el
contenido completo de la copia guardada al confirmar y se vuelven a validar
las carpetas. Si cambió, hay que revisar otra vez. El formato no admite
un campo de confianza. No se confía automáticamente en una plantilla por
haberla usado antes.

Cada orden corre mediante `sh -c` en su directorio antes de la shell
interactiva. Los cambios en archivos permanecen. Los cambios de variables
o directorio en esa subshell no se heredan. Una orden larga puede retrasar
el prompt. Los paneles arrancan de forma independiente. Si uno falla,
comprueba los demás antes de reintentar para evitar duplicar tareas.
La autorización cubre el texto, no las versiones de scripts o programas
que invoque. Revisa también esos archivos. Las órdenes comparten los
permisos del usuario o de la app. El TOML, sus exportaciones y los argumentos
de proceso pueden revelar su contenido. Nunca incluyas credenciales.

## Formato TOML v1

| Campo | Valores |
|---|---|
| `version` | Entero 1. Se rechazan versiones y campos desconocidos |
| `name` | 1–40 letras ASCII, números, guiones o guiones bajos. Se distingue entre mayúsculas y minúsculas |
| `columns` | Booleano. Con dos paneles, verdadero para columnas y falso para filas |
| `split_x`, `split_y` | Porcentajes enteros del 25 al 75 |
| `focus` | Posición del panel activo contando desde 1 |
| `[[panes]]` | De una a cuatro entradas ordenadas |
| `title` | Hasta 24 unidades UTF-16. Letras, números, espacios internos y `._-`. Único sin distinguir mayúsculas |
| `dir` | Carpeta existente relativa a HOME, hasta 1024 bytes. Un punto representa HOME. Sin enlaces simbólicos, segmentos vacíos ni recorridos con dos puntos |
| `profile` | `shell` predeterminado o `c` para definir `LC_ALL=C` |
| `startup` | Opcional. Una línea de hasta 1024 bytes sin controles. Se bloquean marcas de dirección bidireccional |

Límite de 64 KiB por archivo UTF-8. Se normaliza el TOML al importar y se
descartan comentarios. El catálogo está en `$HOME/.nebula/workspaces` y en
la CLI se puede cambiar la raíz con `NEBULA_HOME`. Guardar sin rutas desde
la CLI usa el directorio actual. Las rutas indicadas en `save` se resuelven
desde allí y deben quedar dentro de HOME. La app y la CLI coordinan la escritura del catálogo con un bloqueo de carpeta
y publican cada proyecto mediante un cambio de nombre atómico. La exportación
por CLI requiere un destino nuevo. Si se interrumpe, comprueba si quedó un
archivo parcial. Para proveedores
de Android y almacenamiento compartido usa el selector de documentos.

## Repetir las pruebas en Linux

```sh
cargo build --release --locked
timeout 65s python3 tests/workspace.py
```

La [prueba](../tests/workspace.py) usa un directorio temporal y una terminal
de control real. Verifica cuatro procesos, sus rutas, el perfil C, entradas
inválidas, cancelación, modificación tras la vista previa y autorización sin
repetición en la apertura siguiente.
