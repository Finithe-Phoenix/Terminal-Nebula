# Compatibilidad de los diagnósticos en Android 10

En el primer ensayo de [0.4.27](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51997043672), Android 15 x86_64 [recibió los ocho lotes](android15.txt) tras reconectar con la cola llena. En Android 10 x86_64 el lector de Python [no llegó a anunciar que estaba preparado](timeout.txt). El [registro de Android](pty.txt) documenta el rechazo de TCSETSF (0x5404) en el PTY de la app. Esta operación corresponde a TCSAFLUSH, el valor predeterminado de tty.setraw en CPython 3.14. El diagnóstico de teclado en Rust usaba la misma operación.

La siguiente revisión selecciona TCSANOW para los lectores de prueba en Android. El diagnóstico de Rust en Android también vacía la entrada disponible mediante lecturas acotadas en modo crudo con VMIN y VTIME a cero. Las esperas de teclas siguen usando poll. La CLI de Linux conserva TCSAFLUSH.

Los trabajos de historial exigen que el lector de Python reciba 256 000 bytes en orden, con el mismo PID de shell después de reconectar. Luego ejecutan el diagnóstico de nueve teclas y cancelan otro con Ctrl+C seguido de texto de prueba. Para pasar, el siguiente comando debe funcionar en la misma shell. Los bytes de los diagnósticos de esos trabajos se envían directamente al PTY. Las pruebas de la interfaz y el teclado físico se registran por separado.
