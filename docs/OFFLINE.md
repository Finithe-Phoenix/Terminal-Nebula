# Desarrollo sin conexión en Nebula

La APK instala Git y CPython para el procesador del dispositivo. Cada
pestaña usa la shell de Android en una pseudoterminal. La barra de Nebula
muestra el estado y la duración de la última orden compatible con mksh.
El perfil de desarrollo prepara HOME, TMPDIR, PATH, EDITOR y el entorno
de Git. El editor funciona también en la CLI de Linux.

Consulta [los comandos nativos de cada equipo](LINUX.md) con `neb linux --check git python3 tr`.

## Del script al commit

Usa una carpeta nueva en una instalación de prueba. Escribe una línea cada
vez. Cada equipo puede elegir un nombre y correo locales para este repositorio.

```sh
cd "$HOME"
neb tool verify
git --version
python3 -V
mkdir taller && cd taller
git init -b main
git config user.name "Prueba local"
git config user.email "prueba@example.invalid"
neb edit check.py
```

En el editor escribe las dos líneas siguientes.

```python
assert sum([2, 3, 5]) == 10
print("prueba correcta")
```

Pulsa **Esc** y después **W** para guardar y salir. Desde la shell, ejecuta

```sh
python3 check.py
git add check.py
git diff --cached
git commit -m "Primera prueba"
git log --oneline -1
git show HEAD:check.py | python3
git bundle create taller.bundle --all
```

La prueba imprime `prueba correcta` y devuelve 0. El último comando genera
un archivo de Git para otra máquina. Contiene el historial de las referencias
exportadas, incluidos los datos que pudieran haberse borrado en commits
posteriores. Revisa el historial antes de compartirlo. Los cambios sin commit
y los archivos ignorados quedan fuera. La opción [Archivos → Exportar](FILES.md) permite compartir el bundle con el
selector de Android. Para copiar el mismo ejemplo por USB desde la APK
depurable, usa un ordenador de confianza con ADB autorizado y un destino nuevo.

```sh
adb exec-out run-as dev.nebula.terminal.debug cat files/taller/taller.bundle > taller.bundle
git clone taller.bundle taller-revisado
git -C taller-revisado fsck --full
git -C taller-revisado log --oneline -1
```

## Editor de texto

| Acción | Pantalla táctil | Teclado |
|---|---|---|
| Guardar | Esc y S | Ctrl + S |
| Guardar y salir | Esc y W | Ctrl + W |
| Salir | Esc y Q | Ctrl + Q |
| Descartar cambios | Repetir Esc y Q | Repetir Ctrl + Q |
| Avanzar o retroceder una palabra | — | Ctrl + derecha o izquierda |
| Mover el cursor | Flechas de la barra | Flechas, Inicio y Fin |

El asterisco del título indica cambios pendientes. El editor abre texto
UTF-8 de hasta 1 MiB. Rechaza enlaces simbólicos, archivos con múltiples
enlaces duros y datos con bytes nulos. Antes de reemplazar un archivo
comprueba que conserva el contenido leído al abrirlo. Si otra pestaña lo ha
cambiado, se informa del conflicto y el búfer sigue abierto. Revisa ambas
versiones antes de descartar una de ellas. Esta comprobación coordina
sesiones de Nebula y no bloquea editores externos. Guarda antes de que
Android termine la sesión. El texto sin guardar solo está en memoria.

## Catálogo local de la APK

| Comando | Resultado |
|---|---|
| `neb tool list` | Versiones y estado de los accesos a Git y Python |
| `neb tool search py` | Búsqueda por parte del nombre |
| `neb tool version git` | Versión incluida en el catálogo |
| `neb tool verify` | Verificación de los archivos nativos de ambas herramientas |
| `neb tool remove python` | Retira los accesos python y python3 para las sesiones locales |
| `neb tool install python` | Valida y activa de nuevo la versión incluida |
| `neb tool update git` | Comprueba la versión entregada por la APK y reconcilia sus accesos |

La activación es local, sin descargas. La retirada conserva los proyectos,
la configuración y los archivos del paquete. No revoca permisos ni detiene
procesos que ya se están ejecutando. Para cambiar de versión se instala una
APK actualizada. El catálogo se limita a versiones conocidas y compatibles
con la firma y ABI de la aplicación. Lee las [precauciones de instalación](ANDROID.md)
y el [modelo de distribución](TOOLS.md).

## Compatibilidad del piloto

| Herramienta | Dónde se ejecuta | Alcance |
|---|---|---|
| sh / mksh y Toybox | Android, según el fabricante | Variables, redirecciones, tuberías, trabajos y utilidades disponibles en el sistema |
| Git 2.56.1 | Android, incluido | Repositorios locales, índice, commits, ramas y bundles. Se compila sin transporte HTTP, Perl, Tcl/Tk ni asistentes gráficos |
| CPython 3.14.11 | Android, incluido | Scripts locales, consola, biblioteca estándar seleccionada, JSON, matemáticas y SQLite. Sin pip, venv, Tk, extensiones SSL, ctypes ni módulos nativos externos |
| neb edit | Android y Linux | Edición básica dentro de la terminal |
| Bash y Zsh | Equipo Linux o CI si están instaladas | Sin distribución en esta APK |
| Neovim | Equipo Linux o CI con instalación propia | Sin distribución en esta APK |
| Rust y Cargo | Linux y GitHub Actions | La compilación del núcleo y de la CLI ocurre fuera del dispositivo |
| Node.js | Equipo de desarrollo o CI | Sin distribución en esta APK |

El permiso de Internet para [SSH y SFTP](SSH.md) alcanza también a la
shell y a los scripts. El Git incluido carece de transporte HTTP y no
utiliza los perfiles SSH. Para el trabajo sin red las dependencias deben estar
disponibles localmente. Ejecutar un script comparte los permisos y los
datos privados de la app con las demás pestañas. Trabaja solo con código
de confianza. El modo privado evita el registro de Nebula y no evita que
el propio Git o Python escriba archivos.
