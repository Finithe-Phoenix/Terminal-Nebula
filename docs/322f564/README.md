# Nebula 0.4.16 · Verificación de herramientas y CLI nativa ARM64

[Revisión 322f564](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/322f5644a1df4d314c6fb7ee6e0edafe147bd887)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51926004939)
· [Método de medición](../PERFORMANCE.md#verificación-de-herramientas-en-linux-arm64)

**Instala el piloto en un dispositivo de pruebas limpio.** El certificado
de depuración difiere del [piloto 0.4.15](../3100c48/README.md) distribuido.
Android impedirá la actualización directa. Conserva la instalación anterior,
prueba la restauración de una [copia externa](../BACKUPS.md) y protege Git
y los archivos ocultos por separado. Consulta la [comparación de firmas](signing.txt).

La APK interactiva de depuración es la versión 25 de
`dev.nebula.terminal.debug`. Admite Android 10 o posterior en ARM64 y
x86_64. Su suma SHA-256 es la siguiente.

```text
b8002814170d286cbd084d1db4cde30d8e250f2eb6700145b78e4f776f74c259
```

## Cuánto tarda la verificación

Cada proceso de Android verifica los binarios de las herramientas en segundo
plano y la primera shell espera al resultado. En Linux se cronometraron
procesos nuevos de `neb tool verify` con los mismos 49 archivos ARM64 de la
APK, un total de 14 633 176 bytes. Se incluyeron el arranque de la CLI
y la comprobación completa con la caché de archivos caliente. Se usaron
30 muestras por versión y arquitectura. La referencia es e58f47d.

| Linux | Mediana anterior | Mediana nueva | p95 anterior | p95 nuevo |
|---|---:|---:|---:|---:|
| [ARM64 en Actions](arm/verification.json) | 38,92 ms | 11,30 ms | 39,17 ms | 11,43 ms |
| [x86_64 local](verification-x86_64.json) | 10,70 ms | 10,66 ms | 15,31 ms | 12,94 ms |

En el [ejecutor ARM64](arm/runner.txt), que anuncia la extensión SHA2, la
mediana bajó un 71 %. En x86_64 fue prácticamente igual. La comparación
agrupa el cambio de versión de RustCrypto y el uso del búfer de 64 KiB.
Solo se comparan versiones dentro del mismo ejecutor. En los dos entornos
cada cliente rechazó las copias modificadas de Git, Python y SQLite y
aceptó el catálogo restaurado. La prueba usó los archivos de la APK como
datos. Queda pendiente medir el arranque de la aplicación en Android ARM64.

## Ejecución de comandos reales

El [registro de Linux ARM64](arm/native.txt) confirma las 100 reconexiones
con el mismo PID, la recuperación del estado de salida, redimensionamiento
de PTY, Ctrl+C, Ctrl+D, el editor, cuatro paneles, Git, Python y 500 tareas
con diez escritores concurrentes. En Linux se usan Git y Python del sistema.
El [artefacto ARM64](arm/SHA256SUMS) incluye la CLI para GNU/Linux con glibc
2.39. En el paquete del piloto los tres informes del artefacto se conservan
aquí y la CLI está en la raíz. Para Android usa la APK con sus propias
herramientas nativas.

En Linux x86_64 se repitieron las 100 reconexiones con el binario de Actions.
El [diagnóstico](linux.jsonl) terminó en 202 ms. El [ensayo JNI local](jni.txt)
incluyó edición en Vim, cambios de tamaño y recuento de descriptores.
La [prueba de carga](host-jni.txt) mantuvo veinte shells con variables
independientes y 20 000 líneas por shell. En la prueba separada de 100 000
líneas el p95 de vuelta al prompt fue de 110,46 ms. No incluye dibujo de la
interfaz Android.

Se verificó la [restauración de copias entre versiones](compat/README.md)
en ambos sentidos con el código JNI de Linux. Los seis archivos y todos
sus bytes coincidieron. La compatibilidad del documento y la posibilidad
de reemplazar la APK instalada dependen de comprobaciones diferentes.

## Reproducibilidad

Los dos trabajos de compilación de la [variante release](output-metadata.json)
produjeron exactamente 30 909 780 bytes, con el mismo
[entorno](toolchain.txt). La suma de la APK sin firmar fue la siguiente.

```text
32bbd8980b6a19ad52aed309eb8321a08c8dcd74e4dda42ea6c55aabceaa2810
```

Se comprobaron el [manifiesto](manifest.xml), la [alineación de 16 KiB](native.txt)
y los 49 archivos del catálogo por arquitectura. Los 102 binarios coincidieron
entre esta APK y las variantes de [depuración](debug.txt) y
[medición](benchmark.txt). La [comparación con 0.4.15](comparison.json)
identificó cambios en los cuatro [binarios de Nebula](native-clients.json)
y los avisos de licencias de Rust.

## Pruebas en Android x86_64

Con una [identidad temporal](release-signatures.json) de la variante release
se comprobó el [reemplazo de 0.4.4 por 0.4.16](installation.txt) en Android
15. Android rechazó el firmante incorrecto y preservó el UID y la APK
original. Con la firma correcta se recuperaron el directorio y la tarea
con salida 17 y se verificó que el archivo solo contenía una escritura.
La [captura](release.png) muestra el resultado. Esta identidad de ensayo
no se utiliza para distribuir el piloto.

La actualización de depuración partió de la [versión 13 recompilada](compatibility.json)
con la misma identidad que el código 25. Se conservaron el commit, la tarea,
los paneles y la configuración. Se excluyó la pestaña privada. Las pruebas
de SSH comprobaron una huella nueva y otra modificada, la pérdida de red,
la reconexión explícita y el cierre. SFTP transfirió 1 049 600 bytes en cada
emulador y comparó el archivo de vuelta.

| Prueba | Android 10 | Android 15 |
|---|---|---|
| Actualizar y recuperar ante error de lectura | [Registro](upgrade-29.txt) | [Registro](upgrade-35.txt) |
| SSH y SFTP | [Registro](ssh-29.txt) | [Registro](ssh-35.txt) |
| Búsqueda entre 100 000 líneas | [Registro](history-29.txt) | [Registro](history-35.txt) |
| Veinte sesiones conservando los PID | [Registro](twenty-29.txt) | [Registro](twenty-35.txt) |
| Reabrir veinte carpetas sin repetir comandos | [Registro](restore-29.txt) | [Registro](restore-35.txt) |

## Diagnóstico en pantallas estrechas

La descripción de las herramientas aparece una vez. En las dos capturas
de teléfono de 320 píxeles de ancho, con teclado visible, cada ciclo
muestra su progreso, código esperado y duración en una línea. La prueba
completa termina con código 0. El 17 corresponde a la tarea interna.

| Emulador | Git retirado | Tres ciclos con Git activo | Captura |
|---|---|---|---|
| Teléfono Android 10 | [Detectado](phone-29-disabled.jsonl) | [1 961 ms](phone-29.jsonl) | [Pantalla](phone-29.png) |
| Teléfono Android 15 | [Detectado](phone-35-disabled.jsonl) | [710 ms](phone-35.jsonl) | [Pantalla](phone-35.png) |
| Tableta Android 15 | [Detectado](tablet-35-disabled.jsonl) | [1 098 ms](tablet-35.jsonl) | [Pantalla](tablet-35.png) |

En [teléfono](offline-29.txt) y [tableta](offline.txt) se editó un script,
se ejecutó Python y se comprobó en Linux el repositorio transferido desde
Android. La [cuadrícula de la tableta](panels.txt) conservó el destino de
las teclas y los cuatro PID al girar y reconectar.

![Cuatro sesiones en tableta](panels.png)

## Rendimiento en Android 15 emulado

En la [variante de medición](latency-benchmark.json) a 60 Hz se tomaron
32 muestras por serie. Los tiempos de entrada y cambio de pestaña son los
de las series con caché. Para el inicio se usaron las 30 muestras de cada
serie con verificación anticipada de las [120 aperturas](startup.json).
La comparación de apertura alterna dos modalidades de la misma APK.
El emulador es x86_64 y comparte recursos con otros procesos.

| Etapa | Mediana | p95 | Objetivo p95 |
|---|---:|---:|---:|
| Arranque en frío | 684,74 ms | 1 244,63 ms | < 500 ms |
| Retorno en caliente | 116,14 ms | 215,84 ms | < 150 ms |
| Eco de tecla | 17,26 ms | 38,60 ms | < 16 ms |
| Cambio de pestaña | 27,97 ms | 36,78 ms | < 50 ms |

Solo el cambio de pestaña cumplió el presupuesto de estas cuatro series.
Los p95 fueron peores que en el [ensayo previo](../3100c48/README.md) en
otra máquina. No se puede atribuir esa diferencia a un cambio concreto
sin repetir la comparación en condiciones controladas. Se mantienen
pendientes las mediciones de velocidad, consumo y estabilidad de ocho
horas en teléfono y tableta Android ARM64.

[Datos de la APK de medición](performance-benchmark.txt) ·
[Datos de depuración](performance-debug.txt) ·
[Resumen de depuración](latency-debug.json) ·
[Prueba del recolector](collector-smoke.json)

## Copias y cierre de la ejecución

Los 20 trabajos de Actions finalizaron correctamente en la revisión
322f564. Se repitieron los dos que fallaron en el primer intento.
En la [primera prueba de capacidad](capacity-first-attempt.txt) se agotó
el tiempo de espera por el foco. La [captura](launcher.png) muestra el
diálogo de Pixel Launcher bloqueando la terminal. En el primer intento de
copia no se pudo confirmar el encabezado de los bytes leídos mediante
ADB y el emulador apareció desconectado inmediatamente después. No se
pudo determinar la causa exacta de esa lectura.

En el segundo intento el [emulador Android 15](backup-35.txt) verificó
la copia de 1 051 070 bytes antes de reinstalar, rechazó la contraseña
incorrecta y conservó la edición local ante un conflicto de destino.
El [segundo dispositivo emulado con Android 10](backup-29.txt) recuperó
los mismos datos y abrió los tres paneles. La huella de los archivos de
prueba coincidió. Se conservó un borrador SSH sin credenciales activas.

El piloto es de depuración. La distribución estable requiere validación
en Android ARM64 físico y la firma definitiva del propietario.
