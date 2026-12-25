# Terminal Nebula

Primer prototipo de persistencia para una terminal Android en Rust. La CLI
`neb` se puede probar en Linux con Rust estable (1.89 o posterior).

## Probar dos sesiones

Desde la raíz del repositorio ejecuta en Bash

```bash
cargo build --release --locked
neb="$PWD/target/release/neb"
"$neb" new backend
"$neb" new frontend
"$neb" cd backend src
"$neb" run backend pwd
"$neb" run frontend pwd
"$neb" run backend sh -c 'exit 17'
"$neb" list
```

La primera sesión apunta a `src` y muestra el código 17. La segunda se
queda en la raíz y muestra 0. Cada llamada inicia un proceso independiente.
Para volver a usarlas, omite los comandos `new`.

## Qué se conserva

Cada sesión guarda su directorio y el resultado del último programa que
terminó (código y duración en milisegundos). Por ahora se usa un archivo por
sesión en `~/.nebula/sessions`. Para cambiar la ubicación define
`NEBULA_HOME` con una ruta absoluta privada y de confianza. Las escrituras
usan reemplazo atómico y un bloqueo por sesión. Mientras se ejecuta un
programa, `list` muestra el último resultado guardado.

Los nombres admiten de 1 a 48 letras ASCII, dígitos, guiones y guiones bajos.
`run` pasa argumentos directamente al programa y devuelve su código de salida.
Si no puede iniciarlo, informa del error y conserva el resultado anterior.
Nebula no registra argumentos ni salida. El historial del shell anfitrión
puede conservar los comandos que escribas.

Usa `neb cd` para cambiar el directorio persistente. Los cambios dentro de un
shell hijo, las variables de entorno y los procesos activos no se restauran.
El próximo hito es una pseudoterminal (PTY) con una shell interactiva y un
servicio Android que permita desconectar y volver a conectar la interfaz.

## Verificación

```bash
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
rustup target add aarch64-linux-android
cargo check --locked --target aarch64-linux-android
```

El flujo **Nebula CI** se ejecuta en pushes, pull requests y de forma manual.
Usa el NDK del runner para enlazar el ejecutable ARM64 (API 29). El artefacto
`neb-cli` contiene los dos binarios. Tras descomprimirlo puede hacer falta
restaurar el permiso de ejecución con `chmod +x`. El binario Android es para
pruebas desde una shell, aún sin APK ni interfaz gráfica.
