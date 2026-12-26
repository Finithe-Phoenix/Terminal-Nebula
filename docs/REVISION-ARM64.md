# Revisar juntos el teléfono y la tableta

El [verificador](../android/tools/check-devices.py) prepara dos fichas para una misma APK firmada y comprueba los informes reunidos en un ordenador. El equipo conserva las notas y anexos originales localmente. El resumen omite nombres de equipo, textos de la terminal, rutas, observaciones y números de serie.

## Kit de GitHub Actions

Descarga `nebula-arm64-review` de la misma ejecución de CI que las APK. Extrae el paquete en una carpeta nueva y comprueba `sha256sum -c SHA256SUMS`. El archivo `REVISION` debe coincidir con el commit revisado. El paquete proporciona las fichas, guías y verificadores. Las APK se descargan aparte. Los JSON de `evidence/` describen certificados temporales y directorios vacíos de CI. Para probar el verificador sin hardware, ejecuta `python3 -B tests/device_review.py` con datos sintéticos.

## Preparar las dos fichas

Usa Linux, Bash, Python 3.10+, JDK 17 y Android SDK Build Tools 35.0.0. Define `ANDROID_HOME`. No hace falta conectar los dispositivos al ordenador para preparar ni revisar las fichas. Las mediciones intermedias sí requieren ADB.

Completa primero la [firma del piloto](PILOT.md) o la [verificación de entrega](RELEASE.md). Identifica el instalador exacto distribuido, el commit de la compilación y la huella SHA-256 del **certificado público** aprobado. Comprueba esa huella por un canal de confianza. No se necesita una clave privada. Trabaja desde la raíz del kit o del repositorio.

~~~bash
REVISION=$(head -1 primera/toolchain.txt)  # En el kit de revisión también sirve REVISION=$(cat REVISION)
datos=(--apk piloto-primero.apk --channel pilot --commit "$REVISION" --certificate "${HUELLA_PILOTO:?Falta la huella pública aprobada}")
python3 android/tools/check-devices.py ensayo --prepare "${datos[@]}"
~~~

Para una candidata de producción usa el canal `release`, su instalador, revisión y certificado. La preparación exige un directorio nuevo. Verifica firma, identidad, arquitectura, SDK mínimo y ausencia de depuración. La revisión Git se declara y debe cotejarse con el registro de compilación. El programa no puede inferirla a partir de la firma.

1. Guarda una copia privada de [Ficha-ARM64.html](Ficha-ARM64.html) y ábrela con un navegador. Funciona sin red.
2. Pulsa **Abrir ficha** y elige `ensayo/telefono/base.json` o `ensayo/tableta/base.json`. Las 41 comprobaciones comienzan pendientes. Se puede importar una ficha anterior de 38 pruebas del mismo equipo y compilación. Verifica siempre la identificación. Las tres pruebas añadidas quedan pendientes.
3. Tras cada bloque pulsa **Guardar JSON** y comprueba la descarga. La ficha no guarda cambios al cerrar la ventana. Conserva cada versión y copia la elegida como `ficha.json` en la carpeta del equipo.
4. Completa las [pruebas físicas](PRUEBA-ARM64.md). Incluye evidencias independientes de teclado, orientación, energía y controles manuales. Trabaja con datos ficticios en una instalación de prueba.

## Archivos por dispositivo

Usa los mismos nombres en `ensayo/telefono` y `ensayo/tableta`. Conserva archivos regulares, sin enlaces. Para las mediciones usa `--form phone` o `--form tablet` según corresponda. Dentro de cada carpeta deben coincidir APK, versión, dispositivo, refresco y revisión. Mantén separadas otras ejecuciones.

| Archivos | Procedencia |
|---|---|
| `ficha.json` | Ficha de 41 resultados, identificación completa y referencias a las observaciones |
| `linux.json` | [Inventario de comandos](LINUX.md) de la APK con Git y Python activos |
| `p1.jsonl` a `p4.jsonl` | [Entrada, pegado y cambio de tamaño](DOCTOR.md#entrada-por-panel) de cada panel |
| `teclas1.jsonl` a `teclas4.jsonl` | [Teclas especiales](DOCTOR.md#teclas-especiales) de cada panel |
| `reposo.json` | [Diez minutos de reposo](PERFORMANCE.md#memoria-cpu-y-batería-por-adb) en primer plano |
| `bateria-reposo.json`, `bateria-carga.json`, `carga.jsonl` | [Dos series de consumo y la carga de salida](PERFORMANCE.md#energía) |
| `jornada.jsonl` | [Jornada de ocho horas](DOCTOR.md#ensayo-de-ocho-horas) con 481 ciclos |

En Nebula usa una pestaña normal y un nombre nuevo. Exporta el inventario desde **Archivos**.

~~~sh
(set -C; neb linux --json > "$HOME/linux.json")
~~~

La comprobación del inventario cubre las herramientas del [ejemplo de Linux](../examples/linux.sh). Ejecuta también el script y registra el resultado en la ficha. La presencia de un comando no garantiza que admita todas las opciones del script.

## Revisión sin conexión

~~~bash
python3 android/tools/check-devices.py ensayo "${datos[@]}"
~~~

Puedes repetirla con resultados parciales. La revisión solo lee los archivos. Si guardas el resumen, utiliza un nombre nuevo.

| Código | Significado |
|---|---|
| 0 | `consistent`. Se comprobaron los informes de ambos equipos y las fichas declaran todas las pruebas correctas |
| 1 | `incomplete`. Revisa `issues` por dispositivo y los números de prueba en `manual.unresolved` |
| 2 | Error de preparación, argumentos, SDK, instalador, identidad de firma o directorio |

Los indicadores `missing/` e `invalid/` identifican ausencias e incompatibilidades. `manual` señala campos sin completar, pruebas pendientes, bloqueadas o fallidas. `device_mismatch` identifica diferencias entre mediciones. `duplicate_day` rechaza reutilizar la misma secuencia de tiempos en los dos equipos. `invalid/energy_pair` exige revisar las dos series y el registro de ráfagas. `idle_budget` indica que el proceso alcanzó al menos 60 MiB de PSS o el 1 % de un núcleo. Conserva y explica cualquier desviación.

**Alcance.** Los JSON son editables. La firma identifica la APK local, y el recolector ADB compara su huella con la aplicación instalada. Los informes de entrada y jornada carecen de identidad de hardware. Una coincidencia de datos no acredita que se usó un teclado físico, que los equipos son distintos ni que hubo interacción humana durante ocho horas. El resumen mantiene `physical_verification_required` y no cierra hitos ni autoriza distribución. Contrasta las pruebas manuales y los resultados integrales con los registros del equipo.
