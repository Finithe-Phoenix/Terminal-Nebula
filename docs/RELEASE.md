# Preparar y verificar una entrega Android

Para distribuir pruebas internas usa [Nebula Piloto](PILOT.md), con su
propio identificador y firma independiente.

Esta ruta prepara la variante `release` de Nebula para la firma del
propietario. La APK sin firmar no se instala. Los certificados de ensayo
de Actions son temporales. El piloto interactivo de depuración sigue
teniendo un identificador y unos datos privados distintos. Conserva los
proyectos y verifica una [copia externa](BACKUPS.md) antes de cambiar
de instalación.

## Seleccionar la compilación

1. Verifica la revisión de Git contra la aprobada para el ensayo. Para
   1.0 se requiere además la etiqueta candidata y los criterios del
   [plan de entrega](../ROADMAP.md). Revisa toda la ejecución de Actions.
2. En `android-build` y `release-rebuild`, dos máquinas Ubuntu 24.04
   compilan desde la misma revisión. Se usa Rust 1.101.0, Cargo.lock,
   NDK 27.3.13750724, SDK 35, Build Tools 35.0.0, JDK 17, Gradle 8.11.1,
   AGP 8.9.2 y Kotlin 2.1.20. Gradle dispone de hasta 2 GiB de heap para analizar las dos variantes con Lint. El [script de compilación](../android/tools/release-build.sh)
   registra la versión efectiva de las herramientas y fija
   `SOURCE_DATE_EPOCH` a la fecha de la revisión en segundos UTC. Así los
   recursos de traducción incorporados por Rust usan la misma marca
   temporal aunque Cargo los extraiga en instantes diferentes. Para repetirlo usa
   dos clones limpios en Linux con esas herramientas, `ANDROID_HOME`,
   Rustup, Python 3.10 o posterior, GNU Make, curl y las licencias del SDK
   aceptadas. Revisa el código de la revisión antes de ejecutarlo.
3. Descarga `nebula-unsigned` y `nebula-unsigned-repeat` de la misma
   ejecución y extrae en carpetas separadas. Conserva `toolchain.txt`.
   El trabajo `release-check` compara los dos archivos completos y las
   versiones. En `nebula-release-evidence` se guardan el informe de
   reproducibilidad, las huellas públicas del ensayo y la instalación.
   Verifica también la suma por un canal de confianza. Dos resultados
   idénticos en CI no demuestran que las dependencias sean seguras ni
   que la compilación se repita en cualquier fecha o máquina.

```bash
(cd primera && sha256sum -c app-release-unsigned.apk.sha256)
(cd segunda && sha256sum -c app-release-unsigned.apk.sha256)
cmp primera/app-release-unsigned.apk segunda/app-release-unsigned.apk
diff -u primera/toolchain.txt segunda/toolchain.txt
```

## Custodia y comprobaciones fuera de CI

El responsable de distribución elige y custodia una identidad estable,
sus copias de recuperación y la autorización de uso. Nunca envíes el
almacén, claves ni contraseñas al repositorio, al chat o a los artefactos.
Registra la huella SHA-256 del certificado público por un canal independiente
antes de firmar. Si existe una versión instalada, conserva su certificado.

Firma en el entorno privado de distribución con Android SDK Build Tools.
El siguiente ejemplo para un almacén local usa las variables de **ruta**
y **alias** definidas por el responsable. La herramienta pide las
contraseñas de modo interactivo. Utiliza un archivo de salida nuevo.
Con Android 10 como mínimo se usan firmas v2/v3. No modifiques ni vuelvas
a alinear la APK tras firmar.

```bash
"$ANDROID_HOME/build-tools/35.0.0/apksigner" sign \
  --ks "$RUTA_ALMACEN" --ks-key-alias "$ALIAS_FIRMA" \
  --v1-signing-enabled false --v4-signing-enabled false \
  --out nebula-firmada.apk primera/app-release-unsigned.apk
python3 android/tools/check-release.py primera/app-release-unsigned.apk \
  nebula-firmada.apk --sha256 "$SHA256_APROBADO" \
  --certificate "$HUELLA_PUBLICA_APROBADA"
```

Las dos sumas se expresan en hexadecimal en minúsculas, sin separadores.
El [verificador](../android/tools/check-release.py) usa `apksigner`, `aapt`,
`zipalign` y `apkanalyzer` de Android SDK Command-Line Tools. Comprueba
el certificado esperado, el identificador `dev.nebula.terminal`, las dos
arquitecturas, la API mínima, permisos, componentes expuestos, depuración
y copia automática. Compara nombres, orden, compresión y contenido de las
entradas con la compilación aprobada. El informe incluye la suma de la
APK firmada que se entregaría al propietario.

Desde el código 40, la [revisión del equipo](REVISION-ARM64.md) permite comprobar en una sola operación las dos compilaciones, el commit incluido dentro de la APK, la firma y la compatibilidad con el instalador anterior. La primera línea de cada `toolchain.txt` debe coincidir con la revisión aprobada.

## Ensayo de actualización y reversión

La [prueba automatizada](../android/tools/release-test.py) firma en un
ejecutor desechable la versión 0.4.4 y la actual con la misma identidad de
ensayo. Una segunda identidad sirve de control negativo. Android 15
emulado debe rechazar el firmante distinto, conservar la instalación y
admitir después la firma adecuada. Se revisan la identidad del paquete,
el directorio de trabajo, la tarea con salida 17, el archivo escrito una
sola vez y el diagnóstico local. No se suben claves ni instaladores
firmados de esa prueba.

Antes de entregar una versión real, repite la [comprobación de actualización](UPDATES.md)
contra la beta firmada por el propietario. Prueba instalación limpia,
actualización y recuperación en teléfono y tableta con la
[ficha física](PRUEBA-ARM64.md). Si falla una verificación, detén la
distribución y conserva la instalación y la copia externa. Una corrección
debe reconocer el esquema instalado y usar la misma identidad con un
código de versión superior. Revisa las licencias, cambios, limitaciones
y resultados antes de autorizar por separado cualquier publicación.

## Avisos incluidos en la APK

Desde 0.4.18 la compilación genera el inventario de dependencias de Rust
para las dos arquitecturas Android. La verificación de cada APK compara
el contenido empaquetado con el inventario generado desde la misma revisión.
Para una comprobación local, desde la raíz del repositorio ejecuta

~~~sh
python3 tests/notices.py
python3 android/notices.py --verify app-debug.apk app-release-unsigned.apk
~~~

Se necesita Cargo y acceso a las fuentes fijadas por Cargo.lock. El script
también puede comprobar una sola APK. Consulta los [criterios de inclusión y
procedencia](../android/licenses/README.md) antes de actualizar dependencias.
