# Nebula 0.4.18 · Informe del piloto interno

La revisión [d8306f7](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/d8306f7) pasó los
[20 trabajos de Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51937652377).
El artefacto de la APK de depuración es nebula-terminal, versión 27, Android 10 o posterior.
Usa un dispositivo de ensayo limpio y datos ficticios.

**Instalación anterior.** La [firma](signing.txt) difiere de la del
piloto 0.4.16 de 322f564. Si ya lo tienes, conserva esa instalación.
Verifica una [copia externa](../BACKUPS.md) y conserva Git y los archivos
ocultos por separado. El ensayo de actualización usó dos APK compiladas
juntas con la misma firma temporal. En [Android 10](upgrade-29.txt) y
[Android 15](upgrade-35.txt) se conservaron los datos y no se repitieron
órdenes. Esto solo valida la [pareja de prueba](compatibility.json).

## Qué se comprobó

- El [teléfono](phone-35-input.jsonl) y la [tableta](tablet-35-input.jsonl)
  de Android 15 emulado pasaron la [prueba de entrada](../DOCTOR.md#entrada-por-panel).
  Tras el zoom, el PTY del teléfono cambió de 19 × 36 a 16 × 29 y el
  de tableta de 21 × 106 a 19 × 97, en filas × columnas. Los casos de
  acentos y AltGr emplearon datos sintéticos. La prueba utilizó las
  interfaces del teclado Android y el diálogo de pegado de la app.
- La [cuadrícula de cuatro terminales](panels.png) [mantuvo el foco y
  los procesos](panels.txt) al rotar. Ocultar un panel permitió que
  terminara la tarea en curso. La recuperación tras cierre creó shells
  nuevas. Los tres diagnósticos rápidos de [Android 10](phone-29.jsonl),
  [Android 15](phone-35.jsonl) y [tableta](tablet-35.jsonl) finalizaron.
  Los archivos con sufijo disabled documentan el fallo esperado al
  desactivar Git. También se [editó y ejecutó Python, se hizo un commit y
  se abrió el paquete Git en Linux](offline.txt).
- En Linux x86_64 y [Linux ARM64](arm64.txt) se hicieron 100 reconexiones
  de una shell y otras 40 durante la entrada en cuatro terminales. Se
  conservaron el PID de cada shell y los marcadores de pegado. Se comprobó
  el nuevo tamaño desde el PTY. En el [ejecutor ARM64](runner.txt)
  la mediana para [verificar 49 herramientas y bibliotecas](verification.json)
  fue de 11,11 ms frente a 38,79 ms en la referencia e58f47d.
- Dos [compilaciones de entrega sin firmar](reproducible.json) produjeron
  los mismos bytes. Las [cuatro APK](builds.json) compartieron 102 ELF
  y 540 recursos idénticos. El [inventario de Rust](notices.txt) coincidió
  con las 179 dependencias resueltas para las dos arquitecturas.
  La [comparación entre revisiones](comparison.json) muestra cambios en
  los avisos y en libneb_core.so para ambas arquitecturas. La biblioteca
  incluye marcas temporales asociadas a cada revisión. Los dos ejecutables
  de la CLI Android coincidieron con los de 92265af. La prueba de
  [instalación](installation.txt) utilizó [certificados temporales](release-signatures.json).

## Rendimiento bajo emulación

Android 15 x86_64, variante de medición sin depurador. Valores en ms.

| Medición | Muestras | Mediana | p95 | Objetivo p95 |
|---|---:|---:|---:|---:|
| Inicio en frío, dibujo inmediato | 30 | 528,76 | 1 148,04 | < 500 |
| Regreso, dibujo inmediato | 30 | 102,03 | 237,32 | < 150 |
| Eco con caché | 32 | 16,60 | 22,16 | < 16 |
| Cambio de pestaña con reutilización | 32 | 20,41 | 23,94 | < 50 |

Solo el cambio de pestaña quedó dentro de su objetivo en esta muestra.
El [arranque](startup.json) incluye también el experimento de aplazar el
primer cuadro. Los [tiempos de entrada](latency-benchmark.json) llegan
hasta la entrega del cuadro al sistema gráfico. La variación entre
ejecutores impide atribuir la diferencia de arranque a un cambio concreto.
Quedan pendientes los tiempos en pantalla, consumo y temperatura de un
teléfono y una tableta Android ARM64, la distribución de teclado real,
el ensayo de ocho horas y la firma estable bajo control del propietario.

## Repetición desde la raíz del repositorio

En Linux con Python 3.11 o posterior, usa el ejecutable para la arquitectura
del ordenador. El siguiente ejemplo corresponde a x86_64. Descarga el artefacto neb-cli de la ejecución indicada y extrae el binario en la raíz.

~~~sh
echo "f68d70507aa5d90217f484a5797c38dcd459d6e78923dcd0e570087b045b2f37  neb-linux-x86_64" | sha256sum -c -
chmod +x neb-linux-x86_64
python3 tests/input.py ./neb-linux-x86_64
python3 tests/live.py ./neb-linux-x86_64
python3 android/tools/check-input.py docs/d8306f7/phone-35-input.jsonl --arch x86_64
python3 android/tools/check-input.py docs/d8306f7/tablet-35-input.jsonl --arch x86_64
~~~

Para la revisión de licencias usa Cargo y las [instrucciones de verificación](../RELEASE.md).
El [plan](../../ROADMAP.md) y la [ficha física](../PRUEBA-ARM64.md) detallan las
pruebas pendientes de la versión estable.
