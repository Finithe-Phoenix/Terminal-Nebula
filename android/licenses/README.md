# Avisos de Rust para Android

El [generador](../notices.py) consulta Cargo con las dos características
de la aplicación y el archivo de bloqueo. Combina los grafos para ARM64
y x86_64. Incluye las herramientas de compilación presentes en los grafos.
Por ejemplo, la macro curve25519-dalek-derive 0.1.1 aparece al resolver
x86_64. El inventario representa los paquetes resueltos. No determina
qué funciones sobrevivieron a la optimización del enlazador.

Para cada dependencia se incluyen nombre, versión, licencia declarada,
repositorio y archivos de la raíz cuyos nombres empiezan por LICENSE,
COPYRIGHT, COPYING o NOTICE. Esto recoge, entre otros, COPYRIGHT-RUST.txt
de cesu8 y NOTICES.md de cfg_aliases. También se comprueba la presencia
de un archivo de licencia o de una excepción revisada con versión exacta.

## Excepciones revisadas

- El paquete publicado de cookie-factory 0.3.3 declara MIT. Su README
  apunta a LICENSES/MIT.txt, ausente del paquete de Cargo. El archivo
  [incluido](cookie-factory-0.3.3-MIT.txt) reproduce el [original del
  repositorio](https://github.com/rust-bakery/cookie-factory/blob/d36b805dbd7dd65f2df947235c5bcc573afe2c76/LICENSES/MIT.txt)
  en el commit registrado por Cargo en .cargo_vcs_info.json. El blob de
  Git es d9e66dc90589bbf32cdf66d1431c03434d65bdf3.
- age 0.13.0, age-core 0.13.0, cesu8 1.1.0, fluent-langneg 0.13.1,
  intl_pluralrules 7.0.2, io_tee 0.1.1 y jni-sys-macros 0.4.1 ofrecen
  Apache-2.0 como alternativa. Sus paquetes no incluyen un archivo LICENSE
  en la raíz. Se conserva la expresión original y se incluye el texto
  común de Apache-2.0 procedente de LICENSE-APACHE de jni-sys 0.4.1.
  El generador comprueba el SHA-256 de ambos textos de referencia.

Al cambiar de versión, revisar licencias, archivos adicionales y fuentes.
Comprobar también los archivos generados para Git, Python, JSch, la
tipografía y el resto de componentes Android. Las comprobaciones automáticas
detectan omisiones concretas y cambios de empaquetado. La revisión de
obligaciones para distribuir el producto sigue abierta en H19.
