# H16 · Una terminal SSH desde Nebula y un archivo de ida y vuelta

[Código 7b05f83](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/7b05f83fde61bf89f00479247acfa4d12d62286e) · [Seis trabajos de Actions correctos](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51875552217) · [Prueba SSH](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51875552217/job/160383873052) · [Guía para equipos](../SSH.md)

APK de depuración 0.4.3-ssh, versión 12. SHA-256
`1ad66c2afd3a9cc2a03025d13e0b2c61a1a2af40759a3174a9fc651f9706aa5c`.
Android 15, API 35, x86_64 en emulación. OpenSSH en el ejecutor Linux
de Actions, enlazado solo a la interfaz local mediante ADB. Se usaron una
cuenta de ensayo con comandos restringidos y claves temporales.

| Verificación del servidor | Perfil de ensayo | Resultado de la transferencia |
|---|---|---|
| ![Huella](ssh-fingerprint.png) | ![Perfil](ssh-profile.png) | ![SHA-256 de la copia](ssh-sftp.png) |

## Lo que se comprobó

1. La [prueba de la interfaz](../../android/tools/ssh-test.py) introdujo
   usuario, servidor y puerto. La conexión inicial se cerró sin iniciar
   sesión. La huella coincidió con la de `ssh-keygen`. Tras confirmarla se
   registró la clave pública de Nebula en el servidor temporal.
2. Se detuvo y volvió a abrir la app. El perfil conservó la huella y
   Android Keystore pudo firmar con la clave existente. El código comprueba
   que la clave privada no tenga una codificación exportable.
3. Se enviaron 1 049 600 bytes aleatorios. Se verificó la huella de la
   subida, se recuperaron los bytes en una ruta diferente y se compararon
   las dos copias con el original. Se rechazó un destino remoto existente.
   El [registro del ensayo](ssh.txt) incluye el SHA-256 de los datos.
4. La terminal privada abrió un PTY de 48 filas y 116 columnas. Se
   confirmó la entrada con un marcador en el servidor. Tras interrumpir
   el socket se observó el estado desconectado y durante dos segundos
   no se produjo otro intento. Desde el perfil se abrió una sesión nueva
   y se verificó entrada y cierre remoto.
5. El servidor se presentó con una segunda clave en el mismo puerto.
   Nebula bloqueó la conexión antes de abrir el PTY. Se eliminó el perfil
   y se comprobó que desapareciera del listado.

Las pruebas Rust cubrieron la entrada, el redimensionamiento y la
conservación de los últimos bytes antes del cierre del socket. El resto
de la matriz ejecutó también el piloto en Android 10 y Android 15,
incluidos los flujos locales de proyectos y archivos. Se inspeccionaron
[ambas arquitecturas](abis.txt). La firma de la APK se comprobó en Actions.

## Alcance

No se probó una red móvil, tmux, servidores de producción ni
[hardware ARM64](../PRUEBA-ARM64.md). El cambio de transporte exige
una nueva conexión. Si un trabajo sobrevivió en tmux, hay que volver
a adjuntarlo desde el servidor. La prueba de Keystore en emulación
no acredita respaldo físico de la clave.

Este piloto incorpora el permiso de Internet, que también alcanza a
los programas locales. Consulta las precauciones del
[piloto de Android](../ANDROID.md) antes de instalarlo.
