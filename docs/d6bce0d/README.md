# Cola de entrada en 0.4.27

[Revisión d6bce0d](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/d6bce0df3664771495a6ba28db4876ebf0dfe36a) · [Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51998719961) · [25 trabajos aprobados](ci.json) · [Artefactos](artifacts.json)

En [0.4.26](base.txt) el [quinto envío](before.txt) de 32 000 bytes a un lector detenido causaba una excepción que cerraba la sesión. En 0.4.27 el trabajador espera a que Rust tenga espacio y conserva el lote entero en memoria. Solo hay que reintentar un envío que la interfaz haya rechazado. Consulta los [límites de entrada](../EMULATION.md#entrada-con-un-lector-detenido).

| Prueba | Resultado |
|---|---|
| [Android 10 emulado](history29/history.txt) | Cinco bloques aceptados antes de la pausa. Tras desconectar y volver, los ocho bloques sumaron 256 000 bytes exactos y la shell mantuvo el PID. |
| [Android 15 emulado](history35/history.txt) | Mismos resultados de cola y PID. En ambos emuladores funcionaron las nueve teclas y la cancelación con texto pendiente. |
| [Linux x86_64 con JNI](stress/linux.txt) | Cinco rondas con 20 lectores detenidos al mismo tiempo. Se compararon 25 600 000 bytes. Las 100 shells respondieron y no quedaron procesos hijos. |
| [Una terminal JNI](after.txt) | La llamada con un arreglo demasiado grande se rechazó antes de copiarlo. |

El [primer intento en Android 10](../eccc740/README.md) reveló una incompatibilidad al activar el modo crudo. La revisión final usó el cambio inmediato. Los resultados de emulación corresponden a x86_64. Queda pendiente la validación en Android ARM64.

## Revisar desde la raíz del repositorio

~~~sh
python3 docs/d6bce0d/check-pressure.py docs/d6bce0d
for api in 29 35; do
  python3 android/tools/check-input.py --mode keys --arch x86_64 docs/d6bce0d/history$api/keys.jsonl
done
~~~

Para repetir la prueba de Linux usa el código de la revisión indicada, Rust, Python 3.11+ y un JDK 21. Ejecuta los comandos siguientes desde la revisión que incluye este informe y sustituye la ruta por la de la copia de d6bce0d.

~~~sh
repo=/ruta/a/d6bce0d
(cd "$repo" && cargo build --locked --release)
bash docs/d6bce0d/stress/run.sh "$repo"
~~~

[Informe de sesiones](summary.json) · [Binarios](native-check.txt) · [Huellas de los certificados de depuración](signing.txt)
