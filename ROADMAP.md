# Nebula Terminal · Plan de entrega 1.0

**Objetivo** — Abrir Nebula en una tableta o teléfono Android ARM64 sin root ni Termux, trabajar en varias terminales locales y remotas y volver al proyecto sabiendo qué sigue vivo, qué terminó y qué se puede recuperar.

**Estado actual** — 14 de 20 hitos verificados. El recuento indica hitos cerrados, no porcentaje de esfuerzo. H07 y H13 tienen [pruebas de Android en emulador](docs/463079d/README.md). H08 pasó la [recuperación tras reinicio y detención forzada](docs/cd4cdef/README.md). H09 pasó las [pruebas de estado, historial y privacidad](docs/0ad14e8/README.md). H10 pasó las [pruebas de teléfono, tableta y TalkBack](docs/c5993c5/README.md) en emulación. H11 ya permite usar [cuatro paneles simultáneos](docs/f47bac7/README.md). Falta comprobar el teclado físico. H12 pasó la [apertura de proyectos tras reiniciar Android y el intercambio con Linux](docs/84efbca/README.md). H14 pasó la [prueba de desarrollo local con Git, editor y Python](docs/22399f2/README.md) en tres emuladores. H15 pasó el [intercambio de un repositorio y un proyecto con el selector de Android](docs/c9400d8/README.md). H16 pasó la [prueba de terminal SSH y SFTP con OpenSSH](docs/7b05f83/README.md) en Android 15 emulado. H06 sigue abierto por la [validación física ARM64](docs/PRUEBA-ARM64.md). Las versiones de la tabla son objetivos de entrega, independientes de la versión inicial del paquete Cargo.

| Entrega | Hitos necesarios | Qué se podrá demostrar |
|---|---|---|
| Prototipo CLI | H01–H02 | Ejecutar una shell real en Linux y guardar su resultado |
| Prueba Android | H03 | Instalar una APK de diagnóstico y comprobar el PTY dentro de la app |
| 0.1 alfa | H03, H05, H06 | Escribir en una terminal Android y ver comandos reales |
| 0.2 alfa | H01–H09 | Cambiar de cliente, volver a una sesión y consultar resultados |
| 0.5 MVP | H01–H12 | Trabajar con paneles, teclado y proyectos en la tableta |
| 0.8 beta | H01–H17 | Desarrollar, transferir archivos y restaurar una copia |
| 1.0 candidata | H01–H19 | Verificar rendimiento, privacidad, estabilidad y actualización |
| 1.0 estable | H01–H20 | Instalar y actualizar una APK firmada con evidencia reproducible |

## La prueba que define el producto

1. Instalar Nebula en Android ARM64 limpio. Sin conexión, abrir dos sesiones y ejecutar un contador largo en la primera. Abrir un editor en la segunda y cambiar el tamaño de los paneles.
2. Desconectar la interfaz mientras el servicio continúa. Volver desde otro cliente autorizado. Comprobar el mismo PID y contador en avance, la pantalla del editor y las entradas independientes.
3. Ejecutar un comando que termine con código 17. Ver su duración y el directorio. Entrar en modo privado y confirmar que la siguiente línea y su salida no quedan en el almacenamiento de Nebula.
4. Forzar la detención y abrir manualmente la app. Repetir tras reiniciar Android. Recuperar los directorios y paneles guardados. Mostrar las sesiones interrumpidas y ofrecer nuevas shells sin ejecutar comandos previos.
5. Crear un proyecto Git local, modificarlo y ejecutar una prueba. Con red, conectar a un servidor de pruebas, validar su identidad y comparar el contenido de un archivo enviado y recuperado por SFTP.
6. Exportar una copia cifrada fuera de la app, restaurarla en una instalación limpia y verificar archivos y preferencias. Actualizar la candidata con la misma identidad de firma y repetir la apertura del proyecto.

Cada paso requiere resultado, versión, dispositivo y enlace a la evidencia. No registrar credenciales ni contenido personal en pruebas o informes.

## Hitos y criterios de aceptación

### A · Base ya verificada

- [x] **H01 · Sesiones guardadas y CI.** `neb new/list/cd/run`, exclusión por sesión, escritura atómica, código de salida y duración. Cuatro pruebas de integración y compilaciones Linux y Android ARM64. [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/1423e38) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51824575789).
- [x] **H02 · Shell interactiva.** `neb shell [nombre]`, PTY, redimensionamiento, Ctrl+C, Ctrl+D, espera del hijo y restauración de terminal en Linux. La prueba interactiva y el enlace ARM64 pasaron. [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/33c789d) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51828022446).

### B · Primera APK y sesiones vivas

- [x] **H03 · Probar Android desde el primer día** (H02). **Versión de diagnóstico.** Crear proyecto Gradle/Kotlin, biblioteca Rust `cdylib`, puente JNI, APK de depuración y trabajo de Actions. Objetivo inicial Android 10+ con ARM64 para entrega y x86_64 para emulación. Abrir un PTY desde el proceso de la app, ejecutar `/system/bin/sh` en su directorio privado, leer `tty`, un marcador aleatorio y salida 17. Cerrar los descriptores y repetir 20 veces. Verificar instalación y ejecución en emulador, distinguir el resultado del ensamblado ARM64. Registrar fallos de SELinux, API y ejecución de binarios. Resultado de 20/20 ciclos, directorio privado y salida 17. [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/eb72297) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51829288591) · [Captura](docs/h03-android15.png).
- [x] **H04 · Gestor Rust y clientes CLI** (H02). Separar el dueño del PTY del cliente. Mantener la CLI anterior y añadir `neb session new/list/attach/detach/info/stop/rename`. Protocolo local versionado, socket privado, validación de identidad, un escritor por sesión, límite de memoria y recuperación de sockets huérfanos. Dos procesos cliente deben reconectarse por turnos al mismo PID, conservar variables y capturar salida entre conexiones. Probar cierre abrupto del cliente, 100 ciclos de conexión, rechazo de otro escritor y ausencia de zombis. Comprobado en Linux. [Guía](docs/SESSIONS.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/3b3f46a) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51833463543).
- [x] **H05 · Emulación y estado de pantalla** (H02). Evaluar `alacritty_terminal` por compatibilidad y licencia. Pasar ANSI/VT, UTF-8 fragmentado, ancho doble, combinaciones, 24 bits, cursor, selección, pantalla alternativa y desplazamiento por pruebas de referencia. Reproducir una sesión de editor después de cambiar tamaño. Limitar secuencias y memoria, bloquear acceso automático al portapapeles desde la salida. Comprobado con pruebas de referencia y Vim en Linux/JNI. [Decisión y límites](docs/EMULATION.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/35bb72d).
- [ ] **H06 · APK 0.1 interactiva** (H03, H05). Dibujar la cuadrícula con texto monoespaciado y cursor. Conectar teclado Android, teclado físico, teclas especiales y desplazamiento. Validar escritura de acentos, pegado multilínea con aviso, Ctrl+C, Ctrl+D, `stty size`, rotación y salida de la shell. Publicar como artefacto de CI con instrucciones. Probar en emulador y registrar por separado el resultado en ARM64 real. [Pruebas del emulador](docs/463079d/README.md) completas, hardware pendiente.
- [x] **H07 · Sesiones Android en segundo plano** (H04, H06). Integrar el gestor mediante un servicio privado con notificación y acción de parada, sujeto a los tipos de servicio admitidos por la versión de Android. No depender de una actividad abierta. Probar cambio de app, pantalla apagada, recreación de actividad y reconexión a varias sesiones. Verificar el mismo PID mientras el servicio vive. Si el sistema lo mata, detectar la interrupción. Documentar límites por versión y fabricante. Probado en Android 15 con dos PID y detención forzada. [Evidencia](docs/463079d/README.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/463079d) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51835783412).

### C · Recuperación y productividad

- [x] **H08 · Persistencia y recuperación** (H04, H07). Esquema versionado SQLite, migración de estados de la CLI donde existan, guardado transaccional y cuotas. Separar estado de proceso, conexión del cliente y datos restaurables. Guardar directorio, tamaño, distribución y resultado. Historial de pantalla en disco solo si se habilita. Simular cierre durante escritura, disco lleno, carpeta eliminada y reinicio. Recuperar el último estado válido sin duplicar tareas ni volver a ejecutar comandos. El historial de pantalla queda en memoria. [Resultados y límites](docs/cd4cdef/README.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/cd4cdef) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51838682642).
- [x] **H09 · Estado por comando** (H05, H08). Integración explícita con shells compatibles, marcas de inicio y fin, código, señal, duración y directorio. Mostrar «desconocido» si faltan eventos. Buscar, filtrar errores y guardar favoritos. Verificar éxito, fallo, interrupción, tuberías y comandos multilínea. El modo privado debe evitar registros y copias de esas entradas en Nebula. Documentar el historial propio de cada shell. La integración con mksh guarda comandos solo al abrir una pestaña con historial. [Resultados](docs/0ad14e8/README.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/0ad14e8) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51842371718).
- [x] **H10 · Diseño y accesibilidad** (H06). Identidad Nebula con temas azul, verde, violeta y AMOLED, contraste, fuentes con licencia, zoom, alto de línea, barra de teclas programable, gestos, ratón, atajos y pantalla completa. Comprobar foco, TalkBack, escala de texto y que el teclado nunca tape la línea activa en teléfono y tableta. Verificado en emuladores con TalkBack 15 en tableta. La prueba manual en ARM64 continúa en H06. [Resultados](docs/c5993c5/README.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/c5993c5) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51849611060).
- [ ] **H11 · Multiplexor para tableta** (H07, H10). Pestañas nombradas, indicador de actividad, paneles horizontales y verticales, redimensionamiento, selección de foco y conversión entre pestaña y panel. Validar cuatro paneles con procesos distintos, teclado físico, rotación y ventana múltiple. Cada pulsación debe llegar solo al panel enfocado. Ocultar un panel conserva su proceso. Implementado y verificado en emulador, incluida ventana flotante con cuatro destinos de teclado. Pendiente de prueba con teclado físico en ARM64. [Resultados](docs/f47bac7/README.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/f47bac7) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51856944727).
- [x] **H12 · Espacios de trabajo** (H08, H09, H11). Guardar y abrir proyectos por UI y CLI. Importar y exportar TOML con versión, distribución, perfiles y rutas. Validar nombres, directorios y duplicados. Abrir un proyecto de cuatro paneles después de reiniciar. Previsualizar comandos de arranque y exigir confianza explícita para ejecutarlos. Cambiar el archivo invalida esa confianza. Verificado en Linux y emuladores Android 10 y 15. En H15 se comprobó también la [exportación e importación de la plantilla con el selector de Android](docs/c9400d8/README.md). [Guía](docs/WORKSPACES.md) · [Resultados](docs/84efbca/README.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/84efbca) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51861052525).

### D · Entorno de desarrollo independiente

- [x] **H13 · Distribución de herramientas ARM64** (H03). Investigar desde H03 las restricciones de ejecución en almacenamiento escribible, Bionic, licencias y políticas de distribución. Empaquetar una herramienta real compatible. Probar su ejecución sin root en dos versiones de Android. Definir catálogo firmado, verificación de integridad, transacciones y reversión. Si el dispositivo impide instalar ejecutables descargados, distribuir herramientas con APK firmadas y documentar la limitación. No asumir rutas de Termux. La CLI Rust incluida en la APK pasó en Android 10 y 15 x86_64. Los ejecutables ARM64 se inspeccionaron sin ejecutarlos. [Modelo de distribución](docs/TOOLS.md) · [Evidencia](docs/463079d/README.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/463079d) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51835783412).
- [x] **H14 · Herramientas y paquetes** (H12, H13). Priorizar shell enriquecida, Git, editor y Python. Probar crear un repositorio, editar un script, ejecutar pruebas y hacer un commit sin conexión. Añadir búsqueda, versión, instalación, actualización y retirada según el modelo admitido. Probar paquetes dañados y actualización interrumpida. Publicar matriz de compatibilidad de Bash, Zsh, Neovim, Rust y Node.js, indicando qué se ejecuta localmente y qué requiere CI. Verificado en Android 10 y 15 con repositorios clonados en Linux. El catálogo usa la versión entregada en la APK. [Matriz y guía](docs/OFFLINE.md) · [Resultados](docs/22399f2/README.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/22399f2) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51865633406).
- [x] **H15 · Archivos** (H10, H12). Explorador, vista previa de texto, edición, importación y exportación por el selector de Android. Limitar acceso a directorios autorizados. Verificar nombres Unicode, permisos revocados, archivos grandes, conflictos y cancelación sin pérdida del original. Verificado en Linux, Android 10 y Android 15 en emulación. Se probó Descargas y la revocación con un proveedor de prueba. [Guía](docs/FILES.md) · [Resultados](docs/c9400d8/README.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/c9400d8) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51870638753).
- [x] **H16 · SSH y SFTP** (H05, H11, H15). Perfiles, claves protegidas mediante Keystore cuando corresponda, verificación de huella y bloqueo ante cambios inesperados. Probar conexión, caída de red, reconexión explícita, transferencia y comprobación de integridad con servidor de pruebas. Separar reconectar SSH de recuperar un proceso remoto mediante tmux. Verificado con claves de Android Keystore y huella fijada, comparando copias de 1 049 600 bytes en un emulador. [Guía](docs/SSH.md) · [Resultados](docs/7b05f83/README.md) · [Código](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/7b05f83) · [CI](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51875552217).
- [ ] **H17 · Copias y reinstalación** (H08, H12, H15, H16). Exportar fuera del almacenamiento privado una copia cifrada y versionada de proyectos, perfiles sin secretos, distribución y preferencias. Usar bibliotecas establecidas y una contraseña recuperable por el usuario, independiente del Keystore de la instalación. Excluir por defecto claves, tokens, historial y procesos. Mostrar contenido antes de restaurar, rechazar corrupción y rutas inseguras. Probar desinstalación, reinstalación y recuperación en otro dispositivo sin sobrescribir cambios silenciosamente.

### E · Candidata y entrega estable

- [ ] **H18 · Rendimiento ARM64 y batería** (H06, H11, H14). Tomar línea base desde la primera APK. Medir y optimizar regiones dañadas, caché de glifos, uso de memoria y paneles ocultos. Evaluar GPU y alternativa compatible según trazas. Adjuntar mediciones antes y después, incluidos consumo y temperatura. Toda desviación de los presupuestos requiere explicación y decisión explícita antes de cerrar.
- [ ] **H19 · Seguridad y estabilidad** (H01–H18). Auditar límites JNI, código inseguro, permisos, IPC, importaciones, salida no confiable, credenciales, dependencias y licencias. Probar emuladores de API mínima y reciente, teléfono y tableta físicos ARM64, poca memoria, sin red, 8 horas de uso y actualización desde beta. Probar la secuencia integral de este documento. Cero fallos abiertos que causen pérdida de datos, exposición de secretos, cierres reproducibles en flujos básicos o bloqueo de instalación.
- [ ] **H20 · Entrega 1.0** (H19). Compilación reproducible desde etiqueta candidata con versiones fijadas. Generar APK de producción con clave del propietario custodiada fuera de Git, verificar firma y SHA-256, instalar y actualizar sin perder datos. Adjuntar guía, licencias, cambios, limitaciones, copia y recuperación, plan de reversión y resultados de CI. Entregar al propietario. La publicación pública requiere autorización separada.

## Modelo de persistencia

| Situación | Al volver | Prueba decisiva |
|---|---|---|
| Cambiar de panel o cerrar el cliente con el gestor vivo | La misma shell y la pantalla actual | Mismo PID, variable y contador |
| Terminar el comando | Resultado final y duración | Código 17 visible tras reabrir |
| Muerte del gestor, detención forzada o reinicio | Estado interrumpido y opción de nueva shell | Ningún comando repetido automáticamente |
| Reinstalación | Solo datos incluidos en una copia externa disponible | Restaurar sin depender de la clave de la instalación anterior |
| Pérdida de conexión SSH | Sesión desconectada | Reanudar trabajo solo si sigue vivo en el servidor |

## Presupuestos de rendimiento propuestos

Son objetivos por verificar. Medir en una APK de rendimiento, sin depurador, registrando modelo, SoC, Android, batería, refresco, carga, temperatura y commit. Usar 30 muestras por escenario temporal como mínimo e informar mediana y percentil 95. Separar el coste de procesos externos del de Nebula.

| Métrica | Objetivo provisional | Método |
|---|---|---|
| Inicio frío / caliente | p95 menor de 500 / 150 ms | Lanzamiento a primer prompt utilizable, sin red |
| Entrada local | p95 menor de 16 ms | Evento a envío del cuadro con eco, registrar aparte presentación en pantalla |
| Cambio de sesión | p95 menor de 50 ms | Selección a primer cuadro correcto |
| Fluidez | 60 Hz y 120 Hz si el panel lo admite | Tiempo de cuadro y cuadros perdidos durante desplazamiento |
| Reposo | PSS base menor de 60 MiB y CPU menor del 1 % de un núcleo | Una sesión inactiva durante 10 minutos |
| Capacidad | 100 000 líneas y 20 sesiones en pruebas separadas | Desplazar, buscar, reconectar y medir memoria bajo presión |
| Energía | Establecer referencia en H06 y evitar regresiones | Comparar 30 minutos en reposo y 30 con carga fija, mismo brillo y red |

## Orden de ejecución y seguimiento

1. **Siguiente entrega.** H17 permitirá conservar un proyecto tras desinstalar la app. La primera prueba exportará una copia cifrada fuera del almacenamiento privado y la restaurará en una instalación limpia sin depender de la clave anterior. Se comprobarán contraseña incorrecta, corrupción, conflictos y exclusión de secretos. H11 necesita teclado físico. H06 permanece pendiente de probar entrada, rotación y energía en hardware ARM64. La próxima revisión de H07 en ese dispositivo incluirá las restricciones del fabricante. La gestión de señales de la CLI se mantiene fuera de la JVM.
2. **Dos rutas que confluyen en H07.** H03 → H05 → H06 permite probar la APK pronto. H02 → H04 aporta el gestor. H13 arranca con los hallazgos de H03 para conocer el coste de distribuir herramientas antes de comprometer el catálogo.
3. **Cada cambio.** Mantener las pruebas de Rust, la prueba PTY y el enlace NDK. Añadir Gradle, pruebas de emulador y artefactos Android desde H03. Separar compilación, ejecución en emulador y prueba en hardware. No marcar una casilla solo por compilar.
4. **Cada cierre.** Actualizar este archivo con commit, ejecución de Actions, prueba de aceptación, limitaciones y siguiente tarea. Registrar bloqueos externos y avanzar en hitos independientes. Revisar estimaciones tras H03, H07 y H13 con datos reales.

## Ampliaciones previstas después de 1.0

| Hito | Dependencia | Criterio de salida |
|---|---|---|
| H21 · Distribuciones opcionales | H13, H17 | Evaluar PRoot sin root, empezar por Debian y validar importación, shell y borrado aislado de datos. Ampliar a Ubuntu y Arch según compatibilidad. Documentar que PRoot no proporciona aislamiento de seguridad |
| H22 · Desarrollo de Nebula desde Nebula | H14, H18 | Clonar el proyecto, compilar el núcleo en ARM64, ejecutar pruebas y enviar el cambio a CI desde la propia app |
| H23 · Escritorio y monitor externo | H11, H12 | Mover un proyecto entre pantallas sin perder procesos, validar DPI, ratón y teclado. Evaluar clientes de escritorio reutilizando el núcleo |

Estas extensiones no bloquean la primera entrega estable. Se prioriza que el flujo básico funcione sin descargas, que las sesiones sean fiables y que el usuario pueda recuperar sus proyectos.
