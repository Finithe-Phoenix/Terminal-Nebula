# Archivos y proyectos sin cable

**Archivos** muestra el directorio de la terminal activa. En teléfono
abre **⋮ → Archivos**. En pantallas de 900 dp o más usa el botón
**Archivos** de la cabecera. El atajo es **Ctrl + Mayús + F**. Utiliza
una pestaña normal. La aplicación no abre el explorador desde una pestaña
privada.

La ruta empieza en `~`, la carpeta personal de Nebula. Si la shell está
fuera de esa carpeta o la ruta está restringida, el explorador vuelve
al directorio personal. **↑** sube un nivel. **↻** actualiza el listado.
**···** alterna la visibilidad de los nombres que empiezan por punto.
**Terminal** vuelve a las sesiones. Los procesos pueden continuar mientras
se usa el explorador, sujetos a los límites del servicio de Android.

## Crear, revisar y editar

- **Nuevo** permite crear una carpeta o un archivo vacío. Los nombres
  pueden llevar espacios, acentos, caracteres no latinos y emojis.
- Toca el nombre de un archivo para ver el tamaño y la vista previa.
  Desde 760 dp, la lista y la vista previa se muestran en paralelo.
- Pulsa **Editar** para cambiar texto UTF-8 de hasta 64 KiB. El botón
  **Guardar** comprueba la revisión abierta. Si otra pestaña cambió el
  archivo, conserva el texto en el editor y usa **Copia** con un nombre
  nuevo. **Cancelar** pide confirmación al descartar cambios.
- Para editar un archivo mayor desde la terminal utiliza
  [neb edit](OFFLINE.md) con texto de hasta 1 MiB. Los archivos grandes
  tienen vista parcial. El contenido binario puede transferirse pero no
  se muestra como texto ni se ejecuta.
- No cierres la aplicación con cambios sin guardar. Los borradores solo
  permanecen en memoria. Crear un archivo nuevo ya crea una entrada vacía,
  aunque luego se descarte la edición.

## Llevar un repositorio a otro dispositivo

En el repositorio de origen comprueba primero qué vas a compartir.

```sh
git status --short
git log --oneline -5
git bundle create equipo.bundle --all
git bundle verify equipo.bundle
```

Un bundle contiene el historial alcanzable desde las referencias
exportadas. Puede incluir secretos de commits antiguos. No transporta
archivos sin commit, dependencias externas, configuración local ni los
objetos externos de Git LFS. Revisa el contenido antes de enviarlo.

1. Abre **Archivos**, selecciona `equipo.bundle` y pulsa **Exportar**.
   En el selector del sistema elige un destino nuevo y vacío. Comprueba
   que Nebula muestre **Exportado** y el tamaño de la copia.
2. En el dispositivo de destino prepara una carpeta con **Nuevo → Carpeta**
   y entra en ella. Usa **Importar** y elige el archivo con el selector de
   Android. Revisa el nombre local y acepta. Si el nombre ya existe, elige
   otro al importar de nuevo. La importación es una copia independiente.
3. Abre una terminal en la carpeta de destino. La navegación del
   explorador no cambia el directorio de la shell. Si elegiste `~/entrada`,
   ejecuta lo siguiente.

```sh
cd ~/entrada
git clone equipo.bundle proyecto
git -C proyecto fsck --full
git -C proyecto log --oneline -1
```

La configuración de los paneles se comparte por separado desde
[Proyectos](WORKSPACES.md). Prepara las carpetas indicadas antes de
importar el TOML. Para conservar un proyecto al desinstalar, comprueba
la copia fuera del almacenamiento privado. Guarda por separado el bundle y la
[copia cifrada de archivos y paneles](BACKUPS.md).

## Ensayo de entrega entre dos integrantes del equipo

El [ensayo de Linux](../tests/handoff.py) usa dos directorios personales
temporales. Una persona guarda un proyecto con cuatro paneles y genera
un bundle de Git y una plantilla TOML. La segunda recibe ambos archivos,
clona el repositorio y después importa los paneles. La prueba compara
el commit de Git y la plantilla, comprueba una ruta con acento y espacio
y ejecuta el script de Python incluido en el commit. Un cambio local
sin confirmar y una nota sin seguimiento se quedan en el origen.

En Linux con Git y Python 3, ejecuta desde la raíz del piloto extraído

```sh
python3 tests/handoff.py ./neb-linux-x86_64
```

Desde el repositorio usa `cargo build --release --locked` y después
`python3 tests/handoff.py`. El ensayo no utiliza datos de tus proyectos.
Para probarlo con dos equipos, clona el bundle bajo la misma ruta
relativa a `~` que figure en los paneles. Por ejemplo, si la plantilla
contiene `equipo/api`, coloca el repositorio en `~/equipo`. La importación
falla si falta una carpeta o si ya existe un proyecto del mismo nombre.

## Permisos, límites y fallos

| Situación | Comportamiento |
|---|---|
| Documento externo | Solo se abre la URI elegida en el selector. La app no solicita acceso general al almacenamiento ni conserva permisos persistentes |
| Permiso revocado | Vuelve a seleccionar el documento. Una copia local ya terminada permanece disponible |
| Importación cancelada | La copia temporal se elimina al gestionar la cancelación y el nombre final queda libre |
| Exportación cancelada o interrumpida | El archivo local se conserva. El proveedor puede dejar un documento vacío o parcial. Verifica el resultado antes de usarlo |
| Destino externo incompatible | Para exportar se necesita un documento nuevo, regular, vacío, con lectura y escritura y sincronización. Si el proveedor no lo permite, usa Descargas |
| Transferencias | Hasta 512 MiB por archivo, en bloques de 64 KiB. Los proveedores pueden tardar en responder a una cancelación |
| Listado | Hasta 2 048 entradas por carpeta. Si se alcanza el límite, usa la terminal para administrar la carpeta |
| Acceso local | Solo archivos normales de un enlace dentro de HOME. Se excluyen enlaces simbólicos, dispositivos, sockets, rutas relativas con `..`, nombres con controles y carpetas reservadas |

El núcleo Rust abre los componentes desde un descriptor de directorio
y rechaza enlaces en cada nivel. Las carpetas reservadas incluyen
`.git`, `.ssh`, `.tmp`, `.nebula` y `.nebula-bin`. Los nombres que empiezan
por `.neb-` se reservan a la app. La navegación no muestra todo lo que
la shell puede leer. No compartas archivos ocultos con credenciales.

Las ediciones e importaciones se preparan en un archivo temporal de la
misma carpeta, se sincronizan y se publican mediante renombrado. Se
comprueba otra vez el destino antes de publicar. El bloqueo de carpeta
coordina escrituras con el editor de Nebula. Otros programas con el mismo
usuario pueden ignorar el bloqueo. Una muerte abrupta del proceso puede
dejar un temporal oculto. Guarda el original hasta comprobar la copia.
