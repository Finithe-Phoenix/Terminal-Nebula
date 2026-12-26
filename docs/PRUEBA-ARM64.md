# Prueba del piloto en un dispositivo físico ARM64

Puedes descargar la [ficha interactiva](Ficha-ARM64.html) y abrirla sin conexión.
Guarda los resultados de cada equipo en un JSON independiente. La [revisión
conjunta](REVISION-ARM64.md) comprueba la APK firmada y los informes de
teléfono y tableta. La ficha actual acepta las 38 comprobaciones de la
versión anterior y añade las tres nuevas como pendientes.

Usa datos ficticios en un dispositivo de prueba. Conserva los proyectos de
cualquier instalación anterior antes de cambiarla. Si la firma es incompatible,
interrumpe la actualización. Desinstalar borra los datos privados.

**Identificación.** Anota canal, revisión, SHA-256 de la APK firmada, modelo, versión de
Android, parche de seguridad, modo de batería, tipo de teclado y orientación.
Identifica teléfono o tableta. Omite números de serie, cuentas y archivos
personales. Adjunta únicamente resultados de esta prueba. Completa una ficha
por dispositivo.

| Prueba | Resultado esperado | Observado |
|---|---|---|
| Arquitectura | `neb --version` muestra aarch64 y `uname -m` identifica el kernel | Pendiente |
| Diagnóstico | En menú, 20/20 · PTY OK | Pendiente |
| Entrada | Escribir `echo café` y confirmar el acento, probar teclas físicas y virtuales | Pendiente |
| Informe por panel | Seguir la [prueba de entrada](DOCTOR.md#entrada-por-panel) con el teclado físico, guardar los cuatro informes y anotar distribución y cambios de foco | Pendiente |
| Pegado | Copiar dos líneas de prueba, cancelar y verificar que no se ejecutan, repetir aceptando | Pendiente |
| Tamaño | `stty size` refleja giros y aparición del teclado | Pendiente |
| Texto e IME | Con escala de sistema 130 % y 200 %, activar Noto Sans Mono, pellizcar y comprobar la línea activa tras `seq 1 60` con teclado visible en ambas orientaciones | Pendiente |
| Teclas especiales | [Comprobar en cuatro paneles](DOCTOR.md#teclas-especiales) la entrega de las combinaciones físicas y de F11 táctil | Pendiente |
| Teclado físico | Ctrl + Mayús + T abre una pestaña, Ctrl + Tab vuelve a la primera, F11 conserva el foco y `echo $$` devuelve el PID esperado | Pendiente |
| Ratón | Rueda desplaza, Ctrl + rueda cambia el tamaño y botón derecho permite seleccionar en pestaña normal | Pendiente |
| TalkBack | Registrar versión. Recorrer cabecera, pestañas, salida, estado y teclas. Escuchar la pestaña elegida, ejecutar `false`, confirmar código 1 y usar las acciones de zoom y desplazamiento | Pendiente |
| TalkBack en privado | Con texto ficticio, comprobar que se oye «Terminal privada», que se omite su salida y que no se ofrece copiar | Pendiente |
| Señales | `sleep 60` termina con ^C y una pestaña de prueba se cierra con ^D | Pendiente |
| Tareas | La segunda pestaña muestra PRUEBA y guarda código 1 para api | Pendiente |
| Reconexión | Mismos PID por pestaña, carpeta conservada y salida pendiente recibida | Pendiente |
| Cierre forzado | Aviso al abrir, ningún comando repetido, archivo con una sola línea | Pendiente |
| Salida | `exit 17` muestra el resultado correcto | Pendiente |
| Notificación | Con permiso concedido se vuelve a la app y se pueden detener las shells | Pendiente |
| Registro | En una pestaña con historial, ejecutar `sh -c 'exit 17'`, filtrar errores, marcar un favorito y buscarlo después de reiniciar | Pendiente |
| Modo privado | En una pestaña privada ejecutar `echo marcador`, comprobar que no aparece en el registro, capturas ni recuperación | Pendiente |
| Cuatro paneles | Anotar los cuatro PID, renombrar, modificar los divisores y verificar `stty size` en cada panel | Pendiente |
| Foco físico | Ctrl + Mayús + 1 a 4 y escribir en cada panel. Ninguna tecla debe ir a otra shell. Repetir en ventana múltiple y al rotar | Pendiente |
| Panel oculto | Lanzar `sleep 15; echo listo-$$`, ocultar y volver a añadir. Mismo PID y resultado visible | Pendiente |
| Proyectos | Crear las carpetas de la [guía](WORKSPACES.md), guardar los cuatro paneles, reiniciar y abrir el proyecto. Comprobar rutas, foco y proporciones | Pendiente |
| Documentos | Exportar TOML, abrir con un editor, cambiar el nombre, importar y verificar la vista previa. Cancelar ambos selectores y repetir con un proveedor externo | Pendiente |
| Arranque | Importar la plantilla Equipo. Abrir sin comandos y después autorizar una vez. Confirmar la ruta y NEBULA solo en la segunda apertura. Comprobar que Restaurar omite esas órdenes | Pendiente |
| Desarrollo local | En modo avión seguir la [guía sin conexión](OFFLINE.md). Verificar las herramientas, editar, ejecutar Python, hacer commit y validar el bundle en Linux | Pendiente |
| Comandos nativos | Exportar el inventario de `neb linux --json`, ejecutar [linux.sh](../examples/linux.sh) en HOME y comprobar NATIVE-OK y el contenido del TAR. Usar una carpeta de prueba nueva | Pendiente |
| Catálogo | Retirar y reactivar Python, abrir otra pestaña y comprobar que se conserva el repositorio | Pendiente |
| Archivos | Editar un nombre Unicode, provocar un conflicto desde otra pestaña y usar Copia. Comprobar ambas versiones y probar rotación mientras se edita | Pendiente |
| Proveedor | Exportar un bundle a Descargas y a un proveedor externo, importarlo en otra carpeta y verificarlo con Git. Retirar acceso y cancelar otra transferencia | Pendiente |
| SSH | Seguir la [guía SSH](SSH.md). Verificar la huella en otro canal, registrar la clave pública, comprobar entrada y giro, interrumpir la red y reconectar manualmente | Pendiente |
| SFTP | Subir y descargar un archivo de prueba, comparar las huellas y comprobar el rechazo de un destino existente. Retirar la autorización del servidor y borrar el perfil | Pendiente |
| Copia y recuperación | Con datos de prueba, completar la [guía de copias](BACKUPS.md) en dos dispositivos. Registrar memoria, tiempo y sumas. Rechazar una contraseña incorrecta y comprobar el conflicto de nombre. Conservar la instalación original | Pendiente |
| Salida larga | En una sola pestaña ejecutar `echo inicio-$$; seq 1 100000; echo fin-$$`. Buscar la marca inicial con el PID de la última línea. Desplazar, desconectar y volver. Confirmar la misma fila y el PID. Registrar PSS antes y después, con teclado táctil y físico | Pendiente |
| Historial en segundo plano | Con datos de ensayo, recorrer varias páginas de salida, buscar una marca y anotar PID y posición. Enviar la app al fondo, usar otra app y volver. Registrar PSS y comprobar la marca, el desplazamiento y el PID si sigue viva la shell. Indicar si hubo aviso de memoria o interrupción del proceso | Pendiente |
| Veinte pestañas | Con datos de ensayo abrir progresivamente 20 shells. Registrar PSS, comprobar el límite al intentar la 21, buscar con Ctrl + Mayús + K y comprobar los PID tras desconectar. Interrumpir si Android muestra avisos de memoria | Pendiente |
| Rendimiento | Adjuntar informes validados del [protocolo de medición](PERFORMANCE.md#memoria-cpu-y-batería-por-adb) con PSS, CPU, temperatura, batería, Hz y revisión. Anotar si el panel tiene refresco variable | Pendiente |
| Consumo | [Dos series de 30 minutos](PERFORMANCE.md#energía) con 61 muestras cada una. Adjuntar el informe de 1 920 ráfagas del PTY y la comparación de temperaturas y descarga | Pendiente |
| Estabilidad de ocho horas | Completar el [diagnóstico de jornada](DOCTOR.md) y adjuntar el informe validado, anotaciones de interacción y registro de fallos | Pendiente |
| Parada explícita | Sin aviso de interrupción después de detener todas las sesiones | Pendiente |

## Ejercicio sin red

En la primera pestaña, desde una instalación de pruebas limpia, ejecuta cada
línea y anota el primer número de proceso.

```sh
echo $$
mkdir -p demo && cd demo
echo prueba > entrada
neb new api
```

Abre una segunda pestaña. Comprueba que el nuevo número es diferente.

```sh
echo $$
neb run api cat entrada | tr a-z A-Z
neb run api grep ausente entrada
echo $?
neb list
```

Vuelve a la primera y ejecuta `sleep 20; echo listo-$$`. Usa **Desconectar**,
bloquea la pantalla y espera 30 segundos. Desbloquea y abre Nebula. Si Android
suspendió la CPU, anota el tiempo hasta ver la salida. Comprueba `echo $$`
en ambas pestañas, y `pwd` y `cat entrada` en la primera. Registra cualquier
restricción de energía y si se pudo volver por la notificación.

Solo en esta instalación de prueba, escribe `echo marca >> control` una vez
desde la primera pestaña. Con ambas shells activas usa **Forzar detención**
desde los ajustes de Android. Abre Nebula manualmente y comprueba el aviso.
Elige **Restaurar**. Comprueba que se abren dos pestañas con PID nuevos.
Confirma que la seleccionada conserva `demo` con `pwd`. Ejecuta
`neb run api cat control` y verifica que
se imprime una sola marca. Comprueba `neb list`. El último resultado debe
haber cambiado al de la lectura, sin repetir la escritura.

Prueba la acción **Detener sesiones** desde la notificación sin trabajo
pendiente. Vuelve a abrir Nebula. Registra si la app arranca sin aviso.
Si el dispositivo está dedicado a pruebas, repite la recuperación después de
reiniciarlo. Comprueba que no arranquen tareas por sí solas y que la lectura
del archivo siga mostrando una sola marca.
