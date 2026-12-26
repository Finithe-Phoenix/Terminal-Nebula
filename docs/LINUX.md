# Comandos de Linux para equipos

Desde la versión 0.4.29, escribe `neb linux` para revisar 109 nombres de uso común. Es un catálogo de comprobación. Cada teléfono tendrá un subconjunto diferente. Puedes seguir usando las órdenes normales de la shell, incluidos alias, funciones y programas ajenos al catálogo.

## Antes de ejecutar un script

~~~sh
neb linux --check grep sort uniq tar git python3
neb linux --check node npm cargo
~~~

La primera columna muestra el nombre y la segunda su procedencia o `falta`. Para decidir si una tarea puede arrancar usa el código de salida.

~~~sh
if neb linux --check grep sort uniq; then
  printf '%s\n' 'api error' 'ui ok' 'api error' |
    neb linux grep error | neb linux sort | neb linux uniq -c
fi
~~~

La última línea debe mostrar una cuenta de 2 para `api error`. Usa `neb linux COMANDO` al necesitar la misma selección de ejecutable que hizo la comprobación. Una invocación sin el prefijo depende de la shell y su PATH. Un ejemplo completo [procesa un registro de compilación, crea un TAR y comprueba su contenido](../examples/linux.sh). Guárdalo desde el selector de archivos en HOME y ejecuta `sh linux.sh`. Usa una instalación de prueba. El ejemplo deja los resultados en `~/nebula-linux-0429` y se detiene si la carpeta ya existe.

## Automatización

~~~sh
neb linux --json --check git python3 tar
neb linux --json | python3 -c 'import json,sys; print([n for n,v in json.load(sys.stdin)["commands"].items() if v is None])'
~~~

El JSON versión 1 contiene `schema`, `os`, `arch` y `commands`. Los valores son `system`, `toybox`, `apk` o `null`. Excluye rutas, usuario, variables de entorno e identificadores del dispositivo. Para comparar equipos usa `neb linux --json` con la misma versión de Nebula en cada uno.

| Operación | Código |
|---|---|
| Listado completo | 0 aunque falten herramientas |
| `--check` | 0 si se localizaron todas las solicitadas, 1 si falta alguna |
| Sintaxis incorrecta o nombre fuera del catálogo | 2 |
| Invocación de un programa ausente | 127 |
| Error al iniciar el ejecutable seleccionado | 126 |
| Programa iniciado | Su propio código, por ejemplo 1 cuando grep no encuentra coincidencias |

## Alcance y límites

- Android busca ejecutables en `/system/bin`. Si falta el enlace, consulta las funciones anunciadas por Toybox e invoca la función por nombre. Los enlaces de sistema a Toybox se cuentan como `system`.
- Git y Python 3 en la APK exigen que la herramienta esté activa y verificada. Si retiraste Git, revisa `neb tool verify git` y `neb tool install git`. Una retirada no sustituye Git por otro binario. El [catálogo de paquetes](TOOLS.md) se actualiza junto con la APK.
- Linux de escritorio y servidores consultan `/usr/bin` y `/bin`. Herramientas de usuario instaladas mediante rustup, nvm o entornos virtuales pueden quedar fuera. Usa `command -v` para consultar tu shell.
- La comprobación determina si Nebula localiza el ejecutable o la función de Toybox. Cada herramienta puede admitir opciones distintas de GNU y Android puede limitar su acceso a recursos. Prueba el flujo real del equipo antes de distribuirlo. La interfaz SSH de Nebula funciona independientemente del comando externo `ssh`.
- La selección inicial ignora PATH. Los argumentos se pasan al programa con `exec`. El programa hereda el directorio, las variables, los descriptores y los permisos de la sesión. Sus subprocesos pueden usar PATH. Revisa cada script, especialmente si invoca una shell o utiliza datos externos.
