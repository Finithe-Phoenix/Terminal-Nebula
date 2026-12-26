# Nebula 0.4.14-update · Actualizaciones y protección de sesiones

[Revisión feb03c2](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/feb03c2)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51915375140)
· [Guía de actualización](../UPDATES.md)

**Si utilizas el piloto 0.4.13, conserva la instalación actual.** La firma
de esa APK difiere de la de este piloto. Android rechazará una actualización
directa. Antes de retirar una instalación verifica una [copia externa](../BACKUPS.md)
y guarda los repositorios Git y archivos ocultos por separado.

El instalador interactivo de depuración tiene código de versión 23 y SHA-256
`525790beb671e960fca1b5e01c3c8b002af5ccb5fb117c139a0d88afd1aa844d`.
La [APK de uso interactivo](debug.txt) y la [de rendimiento](benchmark.txt)
incluyen los mismos 102 binarios nativos para ARM64 y x86_64. El ensayo se
realizó en emuladores x86_64. Las pruebas de actualización desde la futura
beta y la validación física de ARM64 siguen abiertas.

## Qué se comprobó con la misma firma

GitHub Actions recompiló [0.4.4, código 13](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/9fdf234c1d499966a98c2e78ea74408b45bb109a)
y el piloto nuevo en el mismo ejecutor. El [informe de compatibilidad](compatibility.json)
incluye versiones, API mínima, arquitecturas y huellas de ambas APK. Se
verificaron también las firmas con la biblioteca Android apksig en este
entorno. Las [huellas de los certificados](signing.txt) corresponden, en
orden, al piloto anterior distribuido, a la recompilación de 0.4.4 y al
nuevo piloto. Solo los dos últimos comparten firmante. La clave temporal
del ejecutor no forma parte de la entrega.

| Comprobación | [Android 10](upgrade-29.txt) | [Android 15](upgrade-35.txt) |
|---|---|---|
| Reemplazo sin desinstalar, UID y huellas verificadas | Correcto | Correcto |
| SQLite del esquema 2 al 3 e integridad de la base | Correcto | Correcto |
| Paneles Backend y Logs, selección y divisores | Conservados | Conservados |
| Resultado y duración de la tarea con salida 17 | Conservados | Conservados |
| Shell terminada con salida 17 en el diálogo de recuperación | Visible | Visible |
| Pestaña privada excluida y órdenes repetidas | Sí, 0 | Sí, 0 |
| Commit Git, integridad, archivo oculto y proyecto TOML | Conservados | Conservados |
| Preferencias, retirada de Python y posterior reactivación | Correcto | Correcto |
| Cuatro enlaces de herramientas apuntan a la versión instalada | Correcto | Correcto |

Se abrieron shells nuevas tras confirmar la recuperación. Los procesos
y las variables de la versión anterior se perdieron al terminar esa versión.

## Si la lectura falla

Tras la actualización correcta se simuló un formato futuro de la base.
La aplicación permitió ejecutar una orden y avisó de que las pestañas eran
temporales. Se restauró la versión de la base mientras el servicio seguía
activo y se solicitó guardar otra disposición. Al arrancar de nuevo se
comprobó que se conservaban los registros anteriores y se esperaba la
decisión del usuario. La protección solo afecta a la disposición de
pestañas. Los archivos y las tareas usan almacenamiento independiente.

## Rendimiento y sesiones

En la [variante de medición](latency-benchmark.json) el p95 del eco fue
de 21,08 ms y el del cambio con caché, 39,64 ms. En desplazamiento, la
caché que sigue las filas redujo el p95 de 27,21 a 16,83 ms. En el
[piloto de depuración](latency-debug.json) el p95 aumentó de 24,36 a
42,47 ms. Las seis comparaciones de imagen coincidieron en ambas APK.
La variación entre emuladores impide generalizar a dispositivos físicos.
[Muestras de medición](performance-benchmark.txt) · [Muestras de depuración](performance-debug.txt)
· [Acceso a contadores](collector-smoke.json) · [Método](../PERFORMANCE.md)

Se conservaron veinte PID y variables al reconectar en [Android 10](twenty-29.txt)
y [Android 15](twenty-35.txt). La recuperación tras detener la app abrió
veinte procesos nuevos sin repetir órdenes en [Android 10](restore-29.txt)
y [Android 15](restore-35.txt). Se verificó también la búsqueda en 100 000
números en [Android 10](history-29.txt) ([imagen](match-29.png)) y
[Android 15](history-35.txt) ([imagen](match-35.png)).

## Copia externa y trabajo del equipo

En la prueba de [Android 15](backup-35.txt) se conservó el documento
cifrado tras reinstalar y se rechazó una contraseña incorrecta. Un
[segundo emulador con Android 10](backup-29.txt) recuperó los mismos datos
y abrió los tres paneles. La copia excluyó los archivos ocultos y las
credenciales SSH activas. Revisa la [guía de copias](../BACKUPS.md).

La tableta emulada ejecutó el [flujo de Git y Python](offline.txt) y
mantuvo los [cuatro paneles](panels.txt) al girar la pantalla. La
[prueba de SSH y SFTP](ssh-35.txt) en Android 15 pasó al repetir ese
trabajo. En el primer intento un aviso de Pixel Launcher bloqueó la vista
del emulador antes de iniciar la conexión.

![Cuatro paneles independientes en la tableta emulada](panels.png)

En los [120 lanzamientos](startup.json), las 30 aperturas en frío con
verificación anticipada dieron una mediana de 649,34 ms y un p95 de
1 169,55 ms. Los 30 retornos dieron 97,84 y 484,26 ms respectivamente.
Ambos p95 superaron los objetivos. H18 y H19 siguen abiertos.
