# Sesiones vivas en la CLI

## Reanudar una tarea en Linux

Abre una primera terminal desde el repositorio. Los ejemplos usan el binario
de una compilación `cargo build --release --locked`.

```sh
export PATH="$PWD/target/release:$PATH"
neb session new backend
neb session attach backend
```

Ya dentro de la shell de Nebula ejecuta lo siguiente.

```sh
export PROYECTO=api
echo "$$"
for n in 1 2 3 4 5; do sleep 2; echo "paso $n"; done
```

Desconecta el cliente con **Ctrl+]** mientras se ejecuta el bucle. Al volver a
la terminal original o desde otra terminal del mismo usuario, con `neb` en PATH
y el mismo directorio de estado, ejecuta estos comandos.

```sh
neb session list
neb session info backend
neb session capture backend
neb session rename backend api
neb session attach api
```

Dentro de la sesión escribe `echo "$$ $PROYECTO"`. Debes ver el mismo PID y
la variable `api`. Los mensajes del bucle quedan en pantalla o en la captura.
Escribe `exit 17` y, una vez fuera, `echo $?` para consultar el resultado.
Al salir de la shell se termina la sesión viva.

| Operación | Efecto |
|---|---|
| `neb session new nombre` | Arranca una shell interactiva en el directorio actual y devuelve el control al cliente |
| `neb session list` | Muestra los nombres de sesiones vivas, PID de la shell y estado de conexión |
| `neb session info nombre` | Consulta una sesión sin tomar el teclado |
| `neb session attach nombre` | Conecta un cliente de lectura y escritura. Requiere terminal interactiva |
| `neb session detach nombre` | Desde otra consola, desconecta al escritor y mantiene la shell |
| `neb session capture nombre` | Muestra texto de la pantalla y hasta 500 filas anteriores de esa sesión |
| `neb session rename nombre nuevo` | Cambia el nombre sin reiniciar el programa |
| `neb session stop nombre` | Termina la shell y retira el socket. Puede perderse trabajo sin guardar |

## Garantías y límites

- Cada sesión viva es un proceso gestor que posee una PTY y espera a su shell.
  El gestor se separa de la terminal de inicio. El cliente puede terminar sin
  que se cierre el extremo maestro. El atajo de desconexión reserva el byte
  `0x1d`. El cliente intenta restaurar la terminal al salir normalmente. Si el
  proceso recibe SIGKILL no puede restaurarla y puede ser necesario usar `reset`.
- Un único cliente puede escribir. Otro cliente puede consultar la captura,
  cambiar el nombre, desconectar o detener la sesión con el mismo UID.
  No hay acceso por TCP ni soporte multiusuario. Cada desarrollador debe usar
  su propia cuenta del sistema.
- Usa un directorio padre privado y de confianza. Los sockets se guardan en
  `$NEBULA_HOME/live` o `~/.nebula/live`, con un directorio de modo 0700.
  Ambos extremos comprueban las credenciales del sistema mediante SO_PEERCRED.
  El protocolo local NEB/1 usa paquetes Unix con un máximo de 8192 bytes.
  El registro bloquea creaciones y cambios de nombre concurrentes. Una nueva
  sesión puede sustituir un socket propio sin gestor, nunca un archivo normal.
- El búfer de entrada y salida aplica contrapresión a partir de 64 KiB.
  El gestor limita la cuadrícula a 160 filas y 320 columnas. La reconexión
  redibuja el estado VT actual, sin reproducir la secuencia original completa.
  La captura es una vista de texto acotada y puede contener información privada.
  El flujo en vivo de la CLI se entrega al emulador anfitrión, sujeto a sus
  políticas de secuencias de escape y portapapeles.
- La salida y las variables de estas sesiones viven en memoria. Un reinicio o la
  terminación del gestor pierde ese estado. Al desconectar no se guardan
  automáticamente los archivos abiertos en editores. Las órdenes anteriores
  `neb new`, `neb cd`, `neb run`, `neb list` y `neb shell` siguen usando los
  directorios y resultados guardados y admiten nombres independientes.
- Esta función se ha diseñado para la CLI de Linux. La APK conserva las
  pestañas durante la vida de la actividad. El servicio de Android que podrá
  mantenerlas al cerrar la interfaz se aborda en H07.

## Verificación

Después de compilar en modo release, ejecuta `timeout 60s python3 tests/live.py`
con Python 3.11+ y sockets Unix habilitados. La prueba usa un directorio
temporal, clientes independientes, una shell real y un proceso que recoge
gestores huérfanos incluso cuando el PID 1 del contenedor no espera a sus hijos.
Comprueba 100 reconexiones al mismo PID, rechazo de un segundo escritor,
Ctrl+C, redimensionamiento, salida sin cliente, cierre abrupto, limpieza,
protocolo incompatible, permisos, 15 000 líneas y código final 17.
