# vt100 0.18.1 en Nebula

Se usa la distribución MIT de [vt100](https://github.com/doy/vt100-rust)
de crates.io. La revisión original de upstream es
`fb0f54ec7222f4805f33cd3ca530229e0a0fe6ad`. El archivo
`vt100-0.18.1.crate` tiene SHA-256
`eb05cdd19ae8707bf6a0a269972c07e6358103a7079faec749dec318a5b3dc23`.
Se preservan los fuentes, la licencia, README, CHANGELOG y el manifiesto
original del autor (`Cargo.toml.orig` pasó a llamarse `Cargo.toml`).

La interfaz pública de esta versión permite leer la vista actual. Mover
esa vista por cada página del historial ensancha las filas compactadas.
Una captura de texto completo une las líneas partidas por el ancho, con
lo que se pierde la correspondencia entre resultado y fila física.

Se añadieron tres métodos de lectura. `Grid::physical_row` localiza la fila
en el historial reciente o la pantalla viva. `Screen::read_physical_row`
utiliza las mismas reglas de texto y anchura que `Screen::rows`.
`Screen::cells_in_row` permite recorrer las celdas visibles de una fila
localizándola una sola vez. El intérprete de secuencias no cambia.

La compactación es una operación aparte. `Screen::compact_scrollback`
delega en `Grid::compact_scrollback`. Omite las filas visibles y utiliza
`Row::compact` para volver a recortar las celdas vacías que se añadieron
al consultar el historial. Se conserva el contenido con atributos y se
omiten las filas con continuación porque volver a ensancharlas borraría
su indicador de ajuste. El método devuelve la diferencia de capacidad
de los vectores de celdas, en bytes.

Para auditar las diferencias y probarlas desde la raíz del proyecto, ejecuta lo siguiente.

```sh
git diff 22c3e7d -- vendor/vt100/src
cargo test --locked --release --lib terminal::history
bash tests/perf-host.sh
```

Al actualizar la dependencia, revisar primero si upstream ya expone
estas operaciones. Conservar desactivadas las características por
defecto. La compilación Android incluye el texto de la licencia en los
avisos de Rust y verifica su presencia en ambas APK.
