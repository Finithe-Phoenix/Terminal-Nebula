# Copias cifradas y reinstalación

**Antes de borrar una instalación, restaura la copia en una carpeta nueva
y comprueba los archivos importantes.** Conserva también el historial de
Git por separado. Este piloto recupera los archivos visibles seleccionados,
la distribución de paneles de un proyecto y las preferencias de apariencia.

La copia se cifra con una contraseña elegida por ti. Guarda esa contraseña
fuera de Nebula, por ejemplo en un gestor de contraseñas. Sin ella no hay
mecanismo de recuperación. La contraseña funciona aunque se haya perdido
el Keystore de la instalación anterior.

## 1. Preparar el proyecto

Guarda los cambios de los editores y pausa las tareas que escriben en el
proyecto. Si todavía no tienes un [proyecto guardado](WORKSPACES.md),
elige **Paneles → Proyectos → Guardar paneles actuales**. También puedes
crear un ejemplo en una pestaña local con estas líneas.

```sh
cd "$HOME"
mkdir -p equipo/api equipo/pruebas
echo ejemplo > equipo/api/entrada.txt
neb workspace save Equipo equipo/api equipo/pruebas
sha256sum equipo/api/entrada.txt
```

Conserva la huella del archivo para compararla al restaurar. El ejemplo
incluye las carpetas `equipo/api` y `equipo/pruebas` con sus subcarpetas.
El contenido de una carpeta hermana quedaría fuera. Un panel en `~`
amplía el alcance a toda la carpeta personal con los filtros de esta guía.

## 2. Crear y verificar

1. Abre **Paneles → Proyectos → Copias cifradas → Crear copia**. En
   pantallas anchas también puedes entrar por el botón **Proyectos**.
2. Elige el proyecto. Si necesitas examinar todo el directorio personal,
   selecciona **Carpeta personal completa**. Esa opción crea una plantilla
   de un solo panel llamado Inicio. Para conservar las distribuciones de
   varios proyectos, exporta cada proyecto por separado.
3. Incluir los nombres, servidores, usuarios y puertos de los perfiles
   SSH activos es opcional. Activa esa casilla antes de elegir el proyecto.
4. Revisa las rutas, el número de archivos y el espacio. Abre **Ver lista
   de archivos**. Si encuentras datos sensibles, cancela, prepara una
   carpeta limpia y vuelve a iniciar la copia.
5. Elige **Definir contraseña**. Usa una frase larga, única y aleatoria de
   al menos doce caracteres y repítela. Pulsa **Elegir destino** y guarda
   el archivo `.age` en un documento nuevo y vacío, por ejemplo en Descargas.
6. Espera **Copia verificada**. Nebula escribe el documento y lo vuelve
   a abrir, descifrar y comparar con el contenido revisado. Si cambió un
   archivo o se interrumpió la escritura, conserva el original y repite
   la operación con otro nombre.
7. Lleva una segunda copia a almacenamiento de confianza fuera del
   dispositivo. En Descargas puede sobrevivir a la desinstalación, pero
   no a la pérdida de la tableta.

## 3. Restaurar sin reemplazar

1. Desde una instalación compatible entra en **Paneles → Proyectos →
   Copias cifradas → Restaurar copia**. Elige el archivo externo y escribe
   la contraseña. Pulsa **Verificar copia**.
2. Examina el resumen y las rutas antes de aceptar. Esta vista no crea
   archivos del proyecto. Puedes cancelar aquí.
3. Revisa el nombre. Para `Equipo` se crearán el proyecto `Equipo` y la
   carpeta `~/Copia-Equipo`. Si alguno ya existe, usa un nombre distinto
   como `Equipo2`. La carpeta original nunca se combina con la copia.
4. Marca **Aplicar la apariencia de la copia** si quieres cambiar tema,
   fuente, tamaño, interlineado, pantalla completa y barra de teclas.
   Los perfiles SSH se pueden añadir como borradores. Ambas opciones
   están desactivadas inicialmente.
5. Pulsa **Restaurar proyecto** y espera la confirmación. Vuelve a la
   terminal y abre el proyecto desde **Paneles → Proyectos**. Cada
   pestaña inicia una shell nueva. Ningún comando anterior se ejecuta.
6. Para el ejemplo comprueba que la suma coincida con la que guardaste.

```sh
sha256sum ~/Copia-Equipo/equipo/api/entrada.txt
cat ~/Copia-Equipo/equipo/api/entrada.txt
```

Si activaste los borradores, abre **⋮ → SSH y SFTP → Borrador** y revisa
los datos. Antes de conectar debes verificar la huella del servidor
por un canal de confianza y autorizar una clave nueva. Consulta la
[guía SSH](SSH.md). Retira de los servidores las claves anteriores que
ya no vayas a utilizar.

## Contenido y límites

| Elemento | Tratamiento |
|---|---|
| Archivos y carpetas | Archivos normales con un solo enlace y carpetas, incluidas las vacías. Se conserva el permiso de ejecución del propietario. No se copian fechas ni permisos de otros usuarios |
| Paneles | Carpetas relativas, títulos, orientación, proporciones, foco y perfiles locales. Se eliminan los comandos de arranque |
| Datos privados de Nebula | Se excluyen procesos, historial de terminal y comandos, registro de tareas, claves privadas, huellas de confianza y preferencias internas |
| Exclusiones por nombre | Archivos y carpetas con punto inicial, incluidos `.env`, `.ssh`, `.git`, `.gitignore` y `.github`. También se omiten enlaces, dispositivos, nombres inseguros y nombres habituales de claves, tokens, bases de datos y credenciales |
| Otros elementos omitidos | Entre otros, `node_modules`, `target`, `build`, `venv`, `__pycache__`, archivos `.bundle` y otras copias `.age` |
| Tamaño | Hasta 256 MiB de contenido, 4096 entradas, 32 componentes por ruta, 900 bytes por ruta y 2 MiB de metadatos. Se requiere espacio libre para preparar la restauración |
| Proveedor externo | El destino debe permitir lectura, escritura, sincronización y reapertura. Usa Descargas si otro proveedor no lo admite |

**Los filtros por nombre no detectan secretos incrustados en código,
documentos o configuraciones.** El contador de omisiones cuenta una carpeta
excluida como una entrada. El nombre externo del documento es visible.
Puedes cambiarlo en el selector para no revelar el nombre del proyecto.

El historial y los archivos ocultos de Git requieren una operación
separada. Conserva un [bundle de Git](FILES.md) verificado y protegido.
Un bundle puede incluir datos sensibles de commits antiguos y no incluye
los cambios sin confirmar. Comprueba tanto el repositorio como los
archivos de trabajo antes de borrar nada.

## Formato y fallos

El motor Rust usa el formato age v1 mediante la biblioteca
[age 0.13.0](https://docs.rs/age/0.13.0/age/), en modo de contraseña.
Dentro del flujo autenticado se guardan la versión de Nebula Backup,
un manifiesto JSON acotado y los bytes de los archivos. Cada archivo
tiene una longitud y una huella SHA-256. No es un ZIP. La app rechaza
versiones desconocidas, rutas fuera de la carpeta, duplicados y comandos
de arranque en el manifiesto. Verifica de nuevo el contenido al confirmar
la restauración para detectar sustituciones posteriores a la vista previa.

La operación puede consumir más de 128 MiB de memoria durante la derivación
de clave. Mantén la app abierta y evita tareas intensivas durante la copia.
La biblioteca age de Rust se distribuye como versión preliminar. La
compatibilidad y el uso de memoria en ARM64 físico siguen pendientes.

Si el proceso muere de forma abrupta puede quedar un documento externo
parcial o una carpeta temporal oculta `.neb-restore-…`. Una interrupción
entre la publicación de la carpeta y el registro del proyecto podría
dejar los archivos en `~/Copia-NOMBRE` sin paneles registrados. Comprueba
esa carpeta antes de volver a intentar la operación con otro nombre.
