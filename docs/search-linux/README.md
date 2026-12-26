# H18 · Primera búsqueda y uso de memoria en Linux

Se comparó el núcleo de [662e38e](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/662e38e)
con el piloto 0.4.10-search. Ambos usaron el mismo programa Java, PTY locales,
Rust 1.101.0 en modo release con la opción `backup`, OpenJDK 21.0.13 y un
equipo Linux x86_64 compartido con AMD EPYC 9V74. La cuadrícula fue de
48 × 140. Las mediciones excluyen la interfaz Android.

## Primera búsqueda en 100 000 líneas

Una JVM nueva ejecutó cada muestra con un heap de 32 MiB y Serial GC.
Se imprimió una marca seguida de 100 000 números y una marca de finalización.
El programa midió el PSS de la JVM antes y después de la primera consulta,
antes de decodificar el resultado en Java. El tiempo incluye el cruce de
JNI y la creación del cuadro de respuesta. Se verificó la fila encontrada,
se buscó otra marca ausente y se comprobó que la posición no cambió.

| Medida por consulta | n por versión | Mediana previa | Mediana actual | p95 previo | p95 actual |
|---|---:|---:|---:|---:|---:|
| Aumento del PSS, KiB | 30 | 1 836 | 32 | 1 844 | 36 |
| Primera búsqueda, ms | 30 | 2,420 | 0,822 | 6,150 | 1,210 |

Se repitió quince veces el orden previa, actual, actual, previa. La
[serie completa](samples.txt) permite calcular la diferencia de cada par
de lecturas dentro del mismo proceso. El PSS mide la memoria residente
proporcional de la JVM completa, incluida la biblioteca nativa. No mide
el máximo de asignaciones transitorias ni la memoria del proceso hijo.

## Cuatro rondas del banco de pruebas JNI

En cada ronda se midió la referencia y luego el piloto. En las series
temporales se agruparon las muestras individuales tras el calentamiento.
En todos los cálculos de p95 se usó la posición 0,95 × n redondeada hacia
arriba contando desde uno.

| Tiempo en ms | n por versión | Mediana previa | Mediana actual | p95 previo | p95 actual |
|---|---:|---:|---:|---:|---:|
| Primera shell a prompt | 120 | 1,923 | 1,920 | 2,584 | 2,842 |
| Tecla a eco decodificado | 160 | 0,203 | 0,068 | 0,284 | 0,142 |
| Ráfaga de 100 000 líneas | 120 | 100,187 | 96,967 | 117,734 | 110,836 |
| Búsqueda con cuadro decodificado | 120 | 1,047 | 0,652 | 1,291 | 0,817 |

La latencia alta de apertura de la shell aumentó en este ensayo. El resto
de los p95 disminuyó. La búsqueda en esta tabla incluye la decodificación
Java y se repite sobre un historial ya desplazado.

En el ejercicio de veinte PTY, cada shell recibió 20 000 líneas. Se
desplazaron 1 000 filas, se hizo una búsqueda sin resultados y otra con
una marca propia de cada pestaña. La mediana de los cuatro incrementos
de PSS entre la barrera previa y la posterior a las búsquedas pasó de
11 026 a 164 KiB. Las veinte sesiones retomaron la entrada y no quedaron
procesos hijos al cerrar. Son cuatro lecturas por versión, insuficientes para
caracterizar los extremos de memoria.

| Ronda | Referencia | Piloto |
|---|---|---|
| 1 | [Previa](before-1.txt) | [Actual](final-1.txt) |
| 2 | [Previa](before-2.txt) | [Actual](final-2.txt) |
| 3 | [Previa](before-3.txt) | [Actual](final-3.txt) |
| 4 | [Previa](before-4.txt) | [Actual](final-4.txt) |

## Repetición

Desde la raíz del repositorio, usa dos directorios de compilación.
El programa del piloto sirve para medir ambas bibliotecas.

```bash
out=$(mktemp -d)
git worktree add --detach "$out/prev" 662e38e
(cd "$out/prev" && cargo build --release --locked --lib --features backup)
cargo build --release --locked --lib --features backup
bash tests/compare-search.sh "$out/prev/target/release" "$PWD/target/release"
for ronda in 1 2 3 4; do
  for dir in "$out/prev/target/release" "$PWD/target/release"; do
    java -Djava.library.path="$dir" -cp target/perf-host dev.nebula.terminal.HostBench
  done
done
```
