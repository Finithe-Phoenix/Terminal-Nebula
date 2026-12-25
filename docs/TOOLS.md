# Herramientas nativas para Android

## Decisión de distribución

La primera herramienta es la CLI Rust `neb` con la característica Cargo
`apk-tools`. Usa la ABI de Android y Bionic. La CLI de Linux se construye por
separado. Un binario de escritorio o un ejecutable que dependa de un intérprete
ELF ausente puede fallar aunque el procesador tenga la misma arquitectura.

Desde Android 10, las apps que apuntan a API 29 o superior tienen restricciones
para [ejecutar archivos escritos en sus propios directorios](https://developer.android.com/about/versions/10/behavior-changes-10#execute-permission).
La app no descarga código ni intenta ejecutar copias extraídas en el directorio
de trabajo. El paquete incluye un ejecutable PIE en
`lib/<abi>/libneb_cli.so`. El nombre sigue la convención del instalador de
Android. El proceso se inicia por la shell, nunca mediante `dlopen`. Gradle
activa la extracción por PackageManager. La ruta depende de la instalación y
se obtiene de `ApplicationInfo.nativeLibraryDir`. Un enlace simbólico privado
`$HOME/.nebula-bin/neb` da un nombre estable al ejecutable instalado. El
directorio va al final de PATH. No agregues otros archivos a esa ruta.

Al actualizar, la primera apertura reemplaza el enlace mediante renombrado.
Si ya existe un archivo normal con ese nombre, se preserva y la shell del
sistema sigue disponible. Un comando ejecutado por el usuario comparte el UID
y los permisos de Nebula, incluidos los archivos de las otras pestañas.
Usa proyectos de confianza. Este diseño no aísla código malicioso.

## Catálogo y actualizaciones previstos para la entrega

- El catálogo inicial es cerrado. La APK lleva `neb`, la biblioteca JNI y
  los avisos de dependencias Rust en `assets/rust-notices.txt`. Las utilidades
  de Android dependen de la imagen del fabricante. Ninguna se redistribuye.
  Git, Python, editor y shell enriquecida requieren evaluar por versión sus
  dependencias, licencias, obligaciones de distribución y funcionamiento sin red.
- Para producción, generar con cada APK un manifiesto de herramientas con
  versión de esquema, nombre, ABI, API mínima, licencia, origen, revisión y
  SHA-256 por ejecutable. Incluirlo bajo la firma del paquete. Verificar tanto
  el certificado del propietario como la integridad de las entradas antes de
  habilitarlas. Rechazar versiones incompatibles o entradas inesperadas.
  Un hash sin firma no autentica el origen.
- Las actualizaciones del catálogo se distribuyen como una unidad mediante
  PackageInstaller. Preparar copia verificable, cerrar sesiones explícitamente,
  instalar el paquete completo del mismo firmante y ejecutar una prueba local.
  Si se interrumpe antes de confirmar, comprobar que el paquete anterior sigue
  intacto. Si el paquete instalado falla, ofrecer una compilación de recuperación
  del mismo firmante con código de versión superior y herramientas anteriores
  compatibles con el esquema de datos. No desinstalar para revertir.
- La APK de pruebas solo incorpora la herramienta fija. El manifiesto de
  producción, la comprobación de identidad estable y el ensayo de reversión
  quedan pendientes. No se ha solicitado publicación en una tienda.

## Verificación

`android/build-native.sh` comprueba el intérprete Android de cada ejecutable.
El trabajo de compilación verifica la firma de depuración y calcula la suma
de la APK. Cada emulador vuelve a verificar esa suma, instala la APK e
introduce [comandos reales en la interfaz](../android/terminal-test.py).
La prueba exige obtener la versión, trabajar desde otro directorio, canalizar
salida y conservar el código de error. El emulador de Android 15 vuelve a
leer un proyecto guardado después de una detención forzada. Las imágenes
x86_64 no sustituyen la prueba en una tableta ARM64.
