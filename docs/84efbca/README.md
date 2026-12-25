# H12 · Proyectos compartidos entre Android y Linux

[Código 84efbca](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/84efbcae767d2c0a99be3bd544113623c55ea73c) · [Cinco trabajos de CI correctos](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51861052525) · [Guía de proyectos](../WORKSPACES.md)

APK de depuración 0.4.0-workspaces, código de versión 9. SHA-256
`17367672a0a40b72498435525565f7b9917251a3cf75e300d9ad13e95db16e60`.
Los tres emuladores x86_64 usaron la misma compilación. Se verificaron
la firma de depuración, los métodos JNI y los segmentos ELF con alineación
de 16 KiB del núcleo y de la CLI en las dos arquitecturas.

## Guardar en la tableta y abrir en Linux

![Vista previa del proyecto Equipo en Android 15](project-preview.png)

En la [cuadrícula restaurada](restored-grid.png) se guardó **Equipo** desde
la interfaz. La CLI de la APK lo listó y exportó. El [TOML obtenido](equipo.toml)
conservó Backend, Pruebas, Logs y Docs, los divisores al 58 % y al 56 %,
el foco en Docs y la carpeta backend en el primer panel. En la captura
ya hay cuatro pestañas abiertas. La app avisa que se necesitan cuatro
plazas para volver a abrir el proyecto. El máximo actual es seis.
[Registro de la prueba de paneles](panels.txt).

En Linux x86_64 se importó ese mismo archivo en un HOME temporal con
una carpeta backend. El ejecutable de Actions lo devolvió idéntico con
`neb workspace show Equipo`. La apertura creó cuatro sesiones con PID
distintos. Se comprobó el directorio de cada proceso en /proc. El primero
estaba en backend y los demás en HOME. La CLI sugirió conectarse a
Equipo-4, como indica el foco. Se detuvieron los cuatro procesos.

La [plantilla de ejemplo](../../examples/Equipo.toml) utiliza otras rutas
y el mismo nombre. Pruébala en un catálogo distinto. En Linux se verificó
que tras la autorización la primera shell mostrara el directorio, la segunda
imprimiera NEBULA mediante una tubería y las otras dos esperaran órdenes.

## Guardar desde la CLI y volver tras reiniciar Android

En Android 10 se ejecutó `neb workspace save Equipo localdev . . .`.
Se [comprobó el cambio del identificador de arranque](reboot.txt) y se
recuperó la sesión interrumpida sin repetir la tarea. Tras salir de esa
shell con código 17, se eligió **Paneles → Proyectos → Equipo → Abrir proyecto**.
Aparecieron cuatro terminales nuevas con un único foco. El comando
`cat input` en el primer panel recuperó la línea esperada en localdev.

![Cuatro paneles abiertos después de reiniciar Android 10](project-reboot.png)

## Autorización y casos de error

- La instrumentación de Android 15 en [teléfono](phone.txt) y
  [tableta](tablet.txt) importó un TOML mediante JNI y pidió la vista
  previa con la CLI real. Se rechazó una segunda importación con el mismo
  nombre. Cancelar, cambiar el archivo antes de confirmar y abrir sin
  comandos dejaron intacta la carpeta de prueba. Se verificaron la ruta
  y `LC_ALL=C`. La apertura autorizada añadió exactamente una línea a un
  archivo. La siguiente apertura sin autorización dejó una sola línea.
- El [test de Linux](../../tests/workspace.py) comprobó el ciclo de exportación
  e importación, rutas con Unicode, rechazo de enlaces, campos desconocidos,
  duplicados, tamaño máximo, validación tras la vista previa y consentimiento
  por terminal de control. Doce procesos compitieron por el mismo nombre.
  Solo uno guardó el proyecto.
- En la [primera ejecución](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51860366921)
  SELinux impidió crear enlaces duros en datos privados de Android. La
  corrección usa un bloqueo de directorio entre procesos y renombrado del
  archivo temporal sincronizado. No se añadieron permisos.

## Alcance

El selector de documentos está integrado. Falta recorrer manualmente los
proveedores externos, la cancelación y los permisos revocados. Aquí se
verificaron el guardado y la apertura por interfaz, la importación mediante
JNI y CLI y la exportación por CLI. El proyecto guarda configuración.
La copia de los archivos de trabajo se aborda en H17. Falta la prueba con
[hardware ARM64 y teclado físico](../PRUEBA-ARM64.md). Esta compilación
usa firma de depuración y puede resultar incompatible con pilotos anteriores.
Haz una copia externa antes de cambiar de instalación.
