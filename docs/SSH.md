# Terminal SSH y copias SFTP

Usa un servidor y una cuenta de pruebas bajo tu control. El piloto de
depuración no está destinado a credenciales de producción. Cada persona
debe crear su propio perfil y registrar su propia clave pública.

## Preparar el primer acceso

1. Pide al administrador el usuario, el servidor, el puerto y la huella
   SHA-256 de la clave del servidor por un canal de confianza. En una
   consola confiable de OpenSSH, el administrador puede consultar
   `ssh-keygen -lf /etc/ssh/ssh_host_ecdsa_key.pub` o el archivo público
   RSA correspondiente.
2. En Nebula elige **⋮ → SSH y SFTP → Nuevo perfil**. Escribe un nombre,
   el servidor o la IP sin prefijo de protocolo, el usuario y el puerto.
   Selecciona **Ver huella**. Esa conexión de comprobación termina antes
   de autenticar al usuario.
3. Compara la huella completa. Usa **Confirmar huella** únicamente si
   coincide. Si difiere, cancela y consulta al administrador.
4. Abre **Clave pública → Copiar clave pública**. Entrega esa única línea
   al administrador para autorizarla en la cuenta de prueba. La clave
   privada se genera en Android Keystore con uso limitado a firma.
5. Vuelve al perfil y elige **Abrir terminal SSH**. Prueba `hostname`,
   `pwd`, `tty` y `stty size` en el servidor. Comprueba el tamaño tras girar
   la pantalla. El comando `exit` cierra la shell remota.

El perfil conserva la huella. Cada inicio y cada copia SFTP vuelven a
comprobarla antes de autenticar. Una huella diferente bloquea el acceso.
Verifica cualquier rotación con el administrador. Tras una rotación
confirmada, retira la autorización anterior del servidor y crea un perfil
nuevo con la nueva huella. Eliminar el perfil también elimina su clave
privada local. No termina sesiones vivas ni revoca la autorización en el
servidor. Desinstalar o borrar los datos de la app puede obligarte a
registrar una clave nueva.

## Qué se conserva

| Acción | Resultado |
|---|---|
| Cambiar de panel o **Desconectar** la interfaz | La conexión puede seguir abierta mientras el servicio y la red sigan disponibles |
| **Cerrar pestaña** o **Detener sesiones** | Se cierra el transporte. El servidor controla qué procesos siguen vivos |
| Corte de red detectado, salida remota o muerte del servicio | No hay reintento automático. Abre el perfil para iniciar otra terminal |
| Abrir el mismo perfil | Se comprueba de nuevo la huella y se solicita una shell nueva |
| Volver a un trabajo en tmux | Solo será posible si la sesión de tmux sigue en el servidor |

Si el servidor tiene tmux instalado, usa `tmux new -s equipo` antes de
iniciar el trabajo. Pulsa **Ctrl+B**, suelta las teclas y pulsa **D** para
separarte. Tras abrir otra conexión, consulta `tmux ls` y ejecuta
`tmux attach -t equipo`. Este paso siempre es explícito.

La pestaña SSH utiliza el emulador Rust y los paneles habituales. Funciona
en modo privado. Nebula omite el historial de comandos, la selección de
salida, las capturas y la restauración de esa pestaña. La shell remota
puede conservar su propio historial y el servidor puede registrar eventos.
El estado de desconexión indica el fin del transporte, sin atribuir un
código de salida al último comando.

## Copiar archivos

Cada transferencia abre una conexión independiente del panel SSH.
Se admiten archivos normales de hasta 512 MiB en carpetas existentes.

1. En una pestaña local prepara un archivo de prueba con
   `printf 'Nebula\n' > ejemplo.txt` desde la carpeta personal.
2. Selecciona el perfil y **Enviar por SFTP**. Usa `ejemplo.txt` como
   origen local y `entrada-nebula.txt` como destino remoto. Comprueba el
   tamaño y el SHA-256 que muestra la app.
3. En **Recibir por SFTP**, usa `copia.txt` como destino local y
   `entrada-nebula.txt` como origen remoto. Compara las huellas y ejecuta
   `cmp ejemplo.txt copia.txt` en la terminal local.
4. Para compartir un repositorio, prepara y revisa un
   [bundle de Git](FILES.md) y envíalo por SFTP como cualquier otro archivo.

La ruta local es relativa a `~`, incluso si cambiaste de directorio en
la terminal. Se aplican las restricciones del [explorador](FILES.md).
Una ruta remota relativa parte del directorio SFTP inicial. Las rutas
remotas absolutas pertenecen al servidor. No uses comodines ni `..`.

La subida relee el archivo temporal remoto y compara su SHA-256 con el
de los bytes enviados antes de publicar un nombre nuevo. El servidor
debe admitir `hardlink@openssh.com`. La descarga compara los bytes
recibidos con la copia temporal local y vuelve a consultar el tamaño y
la fecha remotos antes de importar. Si necesitas autenticar el contenido
de origen, compara la huella con una recibida por un canal de confianza.

Deja espacio para las copias temporales. Durante una transferencia mantén
la app en primer plano. Una cancelación puede tardar si la red no responde.
Tras una interrupción verifica el destino y comprueba si el servidor
conserva una carpeta temporal `.neb-…`. La app rechaza nombres ocupados.
No hay reanudación de copias parciales ni sincronización de carpetas.

## Compatibilidad y límites del piloto

- Android 10 o posterior. Hasta 32 perfiles y seis pestañas totales.
  Autenticación de usuario por clave ECDSA P-256 de Android Keystore.
  No se importan claves privadas, contraseñas ni certificados personales.
  El uso de la clave no requiere biometría. El respaldo por hardware
  depende del dispositivo.
- El cliente admite claves de servidor ECDSA P-256 o RSA con SHA-2.
  El intercambio de claves usa ECDH P-256 o P-384. Solo se ofrecen
  AES-GCM o AES-CTR con MAC SHA-2 en modo encrypt-then-MAC. Un servidor
  configurado exclusivamente con Ed25519 no es compatible con esta
  versión. Conserva la política de tu organización.
- El permiso de Internet pertenece a toda la app. Los programas locales
  comparten el usuario de Nebula y pueden acceder a la red y a datos
  privados, incluidos los metadatos de perfiles. Ejecuta solo código
  confiable. Keystore limita la extracción de claves, sin aislar el uso
  de la clave frente a código que controle la app.
- [JSch 2.28.10](https://github.com/mwiede/jsch) se incorpora con
  [versión y SHA-256 fijados](../android/tools/ssh.py). El APK incluye
  los avisos de licencia en `assets/ssh-notices.txt`. La integración es
  nativa de Android. No se instala un ejecutable `ssh` en la shell y
  Git local no utiliza estos perfiles como transporte.
