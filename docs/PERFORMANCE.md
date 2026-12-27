# H18 · Primera medición del núcleo Rust en Linux

Esta prueba mide el trayecto entre una JVM, el puente JNI, el emulador
de terminal y una shell de Linux. Permite comparar cambios en Rust bajo
la misma carga. La interfaz de Android, el compositor, el teclado y el
consumo de la batería quedan fuera de esta medición.

## Repetir la prueba

Desde la raíz del repositorio, en Linux con Rust estable, JDK 17 o 21,
`seq`, `timeout` y acceso a PTY, ejecuta lo siguiente.

```sh
bash tests/perf-host.sh
```

El [script](../tests/perf-host.sh) compila en modo release con la opción
`backup`. La [prueba](../tests/HostBench.java) usa un directorio temporal,
`/bin/sh` y una cuadrícula de 48 filas por 140 columnas. GitHub Actions
registra los tiempos en el trabajo `verify`. Un fallo funcional detiene
la prueba. Los tiempos de un ejecutor compartido son orientativos.

## Referencia inicial

[Núcleo 9fdf234](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/9fdf234)
· [Muestras en nanosegundos](9fdf234/host-jni.txt)

Linux x86_64 en un entorno compartido, AMD EPYC 9V74, Rust 1.101.0 y
OpenJDK 21.0.13. La JVM ya estaba abierta al iniciar cada medición.

| Tramo | Muestras | Mediana | Percentil 95 |
|---|---:|---:|---:|
| Abrir una shell hasta decodificar su primer prompt | 30 | 2,6504 ms | 2,8818 ms |
| Enviar un carácter hasta decodificar su eco | 40 | 0,1838 ms | 0,2523 ms |
| Enviar una orden que genera 100 000 líneas hasta recibir el siguiente prompt | 30 | 87,6038 ms | 96,7023 ms |

Se descartan cinco repeticiones de calentamiento para apertura y eco,
y dos para la salida masiva. La mediana usa el promedio de los dos
valores centrales. El percentil 95 usa la posición 0,95 × n redondeada
hacia arriba, contando desde uno. La tercera fila incluye lanzar
`seq`, generar la salida y procesar los cuadros hasta el marcador final.

### Límites observados

- Tras la ráfaga se vio la última línea y se pudo retroceder 2000 filas
  hasta el número 97 955. Poder procesar la salida completa no garantiza
  que se pueda buscar en las primeras filas.
- En una prueba separada se mantuvieron 20 shells Linux simultáneas.
  Cada hilo comprobó una variable propia antes y después de la barrera.
  Al cerrar quedaron cero hijos. Android admite hasta 20
  pestañas por servicio y hasta cuatro paneles visibles.
- Los resultados describen una sola máquina. Al comparar versiones hay
  que repetir el ensayo en el mismo equipo y conservar las muestras.

## Veinte shells y uso de memoria

El [ensayo de veinte terminales](2d298a8/README.md) incluye desconexión
y recuperación en dos emuladores y mediciones de memoria. En Linux el
programa de prueba lanza veinte ráfagas de 20 000 líneas, comprueba el
desplazamiento y confirma que cada PTY conserva su variable al volver.

## Coste del historial largo

Se ejecutó `bash tests/perf-host.sh` alternando tres veces la revisión
[9dfccc1](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/9dfccc1)
y la revisión [a072813](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/a072813).
Ambas corrieron en el mismo entorno compartido Linux x86_64 con AMD EPYC
9V74, Rust 1.101.0, OpenJDK 21.0.13 y una cuadrícula de 48 × 140.
Se agruparon las muestras individuales de las tres rondas de cada versión.

| Tiempo en ms | n por revisión | Mediana antes | Mediana ahora | p95 antes | p95 ahora |
|---|---:|---:|---:|---:|---:|
| Shell a primer prompt | 90 | 2,002 | 2,063 | 2,794 | 2,588 |
| Tecla a eco decodificado | 120 | 0,195 | 0,206 | 0,279 | 0,428 |
| 100 000 líneas a prompt | 90 | 88,213 | 99,254 | 103,262 | 112,721 |
| Buscar una marca cercana al inicio y decodificar el cuadro | 90 en el piloto | — | 1,029 | — | 1,235 |

Muestras originales de la [primera](a072813/before-1.txt), [segunda](a072813/before-2.txt)
y [tercera](a072813/before-3.txt) ejecución de referencia. Con el historial
nuevo se guardaron también la [primera](a072813/after-1.txt),
[segunda](a072813/after-2.txt) y [tercera](a072813/after-3.txt) ejecución.

La prueba de desplazamiento pasó de 2 000 a 100 000 filas. El tiempo
mediano de la ráfaga creció un 12,5 %. La mayor variación del eco se dio
en la primera ronda del piloto. En el ejercicio separado con 20 PTY
y 20 000 líneas en cada una, la mediana del PSS de la JVM con carga
pasó de 236 494 a 239 070 KiB. Es el proceso completo con sus asignaciones
previas. Estos datos no aíslan el coste del archivo de texto en memoria
ni determinan la latencia percibida en Android.

## Lectura sin desplazar la pantalla

El [ensayo de la primera búsqueda](search-linux/README.md) mide cuánto
crece la memoria al buscar la primera fila tras una ráfaga de 100 000
líneas. También mide búsquedas concurrentes en veinte PTY. Los datos
anteriores siguen disponibles como referencia histórica.

La [comparación en Android](8ab94aa/README.md) incluye la primera búsqueda
entre 100 000 líneas y una búsqueda en cada una de veinte pestañas.

## Compactar el historial con las sesiones abiertas

El [ensayo de Linux](trim-linux.txt) recorre 40 ventanas de 48 filas en
cada una de las veinte shells cargadas. Regresa a la misma coincidencia
antigua, compacta las veinte terminales en paralelo y compara los cuadros
byte a byte. Una segunda compactación inmediata debe devolver cero.
Después cada shell acepta una orden y conserva su variable.

En esa ejecución se redujo la capacidad reservada por los búferes Rust
en 166 446 400 bytes en total. La mediana de las veinte duraciones fue
1,90 ms y el p95 fue 2,32 ms. El PSS de la JVM pasó de 254 648 a
254 688 KiB. El asignador puede reutilizar la memoria liberada sin devolver
esas páginas al sistema. Estos datos no demuestran una reducción del PSS.

En los emuladores de API 29 y 35, la prueba instrumentada llama a
`onTrimMemory(TRIM_MEMORY_BACKGROUND)` en el servicio enlazado. En
`twenty.txt` mide las veinte pestañas después de avanzar diez veces
por el historial. En `history.txt` lo hace al buscar el principio de
100 000 números en una sola pestaña. Se comprueban los cuadros, la
continuidad del desplazamiento y los PID. Se registra la capacidad liberada,
el cambio en las asignaciones nativas y el PSS del proceso de la aplicación.
Es un aviso simulado. Queda pendiente la prueba con poca RAM física.

Los [resultados en Android](b06f6b6/README.md) incluyen mediciones del
proceso con veinte shells y con una sola después de 100 000 números.

## Revisión 0.4.31

El [informe de la revisión ceeec4d](ceeec4d/README.md) reúne 272 aperturas,
el detalle de las pulsaciones, desplazamiento, reposo, 20 sesiones e historial.
Se verificaron los datos originales de Android 10 y 15 en emuladores x86_64.
El script de medición se puede usar con la variante benchmark en un perfil
de prueba ARM64, Android 12 o posterior. El control de ADB se probó con un
transporte simulado. Queda pendiente la ejecución física.

En las 32 pulsaciones con caché, el texto quedó listo en menos de 16 ms.
Doce cuadros llegaron a enviarse en ese tiempo. En la pulsación más lenta,
el texto estuvo listo a los 0,45 ms, el predibujo ocurrió a los 77,52 ms
y el envío a los 181,14 ms. El p95 del total fue de 28,16 ms. Se requiere
una comparación en hardware antes de atribuir el retraso a una causa.

## Lo que falta para cerrar H18

Medir en una APK de rendimiento sin depurador. Registrar el tiempo desde
el evento de teclado hasta el cuadro con el eco y, por separado, su
presentación en pantalla. Repetir para un cambio de panel con marcadores
distintos por sesión. Comparar antes y después del cambio en el dibujo,
con la misma resolución, frecuencia de refresco y contenido.

Aplicar los [presupuestos de rendimiento](../ROADMAP.md) y el
[protocolo físico](PRUEBA-ARM64.md). Probar en ARM64 desplazamiento, búsqueda
y reconexión con 100 000 líneas conservadas y medir por separado
20 sesiones bajo presión de memoria. Registrar PSS, CPU, consumo,
temperatura y cuadros perdidos. H18 sigue abierto.

## Inicio en frío y regreso a una sesión viva

La [primera serie completa](5764d0a/README.md) compara 120 aperturas.
El trabajo `android-startup` de GitHub Actions usa Android 15 y la variante
`benchmark`, con la depuración desactivada y firma temporal. Se instala
con el identificador `dev.nebula.terminal.benchmark`. La variante de uso
diario no incorpora el observador ni el lanzador de pruebas.

Desde el protocolo `first-draw-v1` ambas modalidades inician la
verificación de Git y Python al crear la actividad. La shell espera el
resultado antes de habilitar las herramientas. El [piloto 0.4.16](322f564/README.md)
y las series anteriores comparaban la verificación anticipada con hacerla
al abrir la primera shell. Esos informes se verifican con los scripts
del commit correspondiente.

En la [comparación anterior](4c275af/README.md) aplazar el primer
dibujo no mejoró de forma consistente el tiempo hasta el primer prompt
con foco. En [0.4.19](3790145/README.md) el protocolo `panel-count-v1` dibujó de inmediato
en ambos modos. La referencia creaba cuatro vistas de terminal desde el
inicio. La alternativa crea una vista y añade las demás cuando se divide
la pantalla. Ambos modos abren una sola shell. Solo la [variante de
medición](../android/app/src/benchmark/kotlin/dev/nebula/terminal/BenchmarkApplication.kt)
acepta la selección de la referencia. En el piloto se crean las vistas a
demanda y se reutilizan durante la vida de la actividad. Ocultar un panel
conserva el proceso. La medición de arranque no cubre el coste de abrir la
primera división.

En 0.4.20 el protocolo `layout-open-v1` usa una sola vista en ambos modos.
En la referencia se abre la base SQLite al crear el servicio. En la
alternativa se solicita la apertura una vez, en el primer arranque de
la actividad, mientras se prepara la interfaz. La apertura, las
migraciones y la consulta se ejecutan en el mismo hilo de trabajo que
ordena las escrituras y los cierres. La consulta de pestañas guardadas
siempre espera a que exista el servicio. Si falla la apertura o la
lectura, las nuevas sesiones quedan temporales y se preserva la base.
La variante de medición permite alternar los modos. El piloto solicita
la apertura anticipada en 0.4.20. En un regreso con el servicio vivo se
reutiliza el mismo estado.

Después de [240 aperturas](b7ed3be/README.md), 0.4.21 vuelve a abrir
la base con el servicio. El protocolo `layout-open-v2` añade la marca
`loaded_ns` cuando el hilo de trabajo termina de leer la disposición y
la preferencia antigua. `service_to_loaded` abarca el intervalo desde la
creación del servicio hasta esa marca. `loaded_to_delivery` mide hasta
que se recibe el resultado en el hilo de interfaz, incluida la espera
en la cola. Se comparan los mismos modos en la variante de medición.

El [ensayo](../android/tools/startup.py) necesita un emulador desechable de
CI. Desactiva Wi-Fi y datos móviles y rechaza una instalación de prueba
preexistente. Hasta 0.4.21 cada pareja empieza con el paquete de medición sin datos y
sin proceso. No se vacía la caché de archivos del sistema. La segunda
apertura requiere que Android haya detenido la actividad, manteniendo la
misma instancia, el proceso de Nebula y la shell del servicio. Se recogen
30 parejas de cada modalidad en bloques de cuatro. En cada bloque la
referencia ocupa la primera y la última posición. Se conservan todas las muestras, incluida la primera.

En 0.4.22 el protocolo `first-frame-v1` abre la base al crear el servicio.
Se retira la apertura anticipada tras las [pruebas de 0.4.21](3431c84/README.md).
Cada uno de los 30 bloques de cuatro aperturas sigue el mismo orden.

1. Se borran los datos de la APK de medición y se comprueba que la lista
   de pestañas esté vacía. Tras el cronometraje se crea un archivo en HOME.
2. Se vuelve a la misma shell, se verifica su variable y se ejecuta `exit 17`.
3. Después del cierre se detiene el proceso de la app sin borrar sus datos.
   La nueva instancia debe leer una sola pestaña con resultado 17.
   Se exigen PID nuevos para la app y la shell. Se lee el archivo anterior.
4. Se vuelve a la segunda shell y se comprueban PID y variable.

La segunda apertura en frío siempre se beneficia de cualquier caché que
haya dejado la primera. También cambian las tareas de inicialización y
el estado de SQLite. La comparación describe esos dos escenarios completos.
No permite atribuir la diferencia a una sola causa.

Solo la APK de medición observa el primer dibujo en frío. `draw_to_loop`
va de `onDraw` al siguiente mensaje insertado al frente de la cola
principal. `draw_cpu` cuenta CPU del hilo principal en ese intervalo.
`draw_to_commit` termina al recibir el aviso de entrega del primer cuadro.
`overlap` mide la intersección de `draw_to_loop` y `loaded_to_delivery`.
`overlap_percent` divide la suma de esas intersecciones por la suma de las
esperas de entrega. El tiempo de pared incluye bloqueos y desalojo del
hilo. Un solapamiento alto por sí solo no identifica trabajo de GPU.

En 0.4.23 el protocolo `first-frame-v2` añade las duraciones de
`Window.OnFrameMetricsAvailableListener` al [ensayo de 0.4.22](94b9d62/README.md).
Solo se escucha la primera notificación de cada ventana nueva, desde la
APK de medición. Si Android indica notificaciones perdidas se rechaza la
serie. El informe cuenta por separado cuántos cuadros tienen la marca
`FIRST_DRAW_FRAME`. Sin esa marca, solo consta que se recibió el primer
informe. Se guardan medida y disposición, dibujo, sincronización, emisión
de órdenes gráficas, intercambio de búferes, tiempo de GPU y duración
total según Android. No se suman las etapas, que pueden solaparse. Una
duración no disponible (−1) reduce el número de muestras válidas de esa
etapa y se omiten su mediana y p95 si hay menos de 30. Un cero informado
por el emulador tampoco demuestra ausencia de trabajo en una GPU física.

### Comparación de fondos de teclas y pestañas

La [prueba de 0.4.23](61866c8/README.md) midió 120,73 ms de mediana
en la emisión de órdenes gráficas en frío con datos guardados. En 0.4.24
`key-shape-v1` compara los fondos redondeados actuales con los mismos
fondos sin radio. Se mantienen la paleta, los textos, las dimensiones,
la respuesta al toque y el número de controles. Las dos variantes evitan
crear fondos transparentes que iban a sustituirse durante la construcción
de los controles. El piloto conserva los fondos redondeados.

En el protocolo inicial cada una de las 15 rondas repite cuatro bloques en el orden redondeado,
recto, recto y redondeado. Cada bloque sigue los cuatro pasos de
`first-frame-v2`. Son 240 aperturas y 30 muestras por combinación de
apariencia, estado inicial y ciclo de vida. La APK de medición registra
cuántos fondos pidió la cabecera y la barra de teclas antes del primer
dibujo y cuántos recibieron radio cero. El verificador exige un recuento
constante, el modo correcto, la marca de primer dibujo en cada arranque
en frío, una sola vista, foco, la ejecución de una orden y las mismas
garantías de persistencia. El número incluye teclas fuera del ancho visible.

Tras [dos series rechazadas](3ea34a2/README.md), `key-shape-v2` fija
17 rondas antes de medir, con 272 aperturas y 34 observaciones por
combinación. La comprobación del tiempo hasta poder escribir, los PID,
el teclado y la persistencia exige las 272 aperturas. Para las fases
de FrameMetrics se usan únicamente los informes marcados por Android como
primer dibujo. Se exige un mínimo de 30 cuadros identificados en cada
uno de los cuatro grupos en frío. Se informa de la cobertura por grupo y
se omiten percentiles de cualquier fase con menos de 30 datos válidos.
Una notificación perdida sigue invalidando el ensayo. Ninguna muestra
se sustituye por otra ni se combina con un intento previo.

En [0.4.24](f2a92ef/README.md) se identificaron 134 de los 136 primeros
cuadros en frío y se midieron las 272 aperturas hasta la primera orden.
Con teclas rectas y datos guardados, el p95 en frío bajó de 682 a 597 ms.
Sin datos subió de 649 a 790 ms y al volver a la sesión guardada pasó
de 105 a 123 ms. Se mantiene el diseño redondeado. El resultado se limita
al emulador x86_64.

La medida principal es el p95 hasta poder escribir en frío con datos
previos. Se revisan también las otras tres condiciones, el foco y las
fases de dibujo. Una mejora en una fase aislada es insuficiente para
cambiar la apariencia del piloto. Antes de adoptar un cambio hay que
comprobar que el efecto se repita y validar en dispositivos ARM64.

El reloj monotónico del dispositivo marca el instante anterior a
`startActivity` en un proceso externo. El valor final procede de
`registerFrameCommitCallback` para un cuadro con el prompt de la shell
activa, la ventana enfocada y el foco de teclado en la terminal. Incluye
la entrega del cuadro al sistema gráfico. No mide su presentación física
en el panel. La prueba comprueba por separado que una orden tecleada
funcione y devuelva el mismo PID y la misma variable al volver. Los
tiempos del lanzador, ADB y la orden de comprobación quedan fuera.

El artefacto `emulator-startup` contiene `startup.json`. Las marcas de
tiempo están en nanosegundos. El resumen usa milisegundos. Un cambio
de identidad, una muestra ausente o un error de foco invalida la serie.
El campo `allocated` indica el número real de vistas en el primer cuadro
utilizable. Desde 0.4.20 siempre vale uno. En 0.4.20 y 0.4.21 cada bloque usa el orden servicio, anticipada,
anticipada, servicio. En frío, `database_open` mide el tiempo que tarda
SQLite en abrir la base y `service_wait` el tiempo desde la creación del
servicio hasta la entrega del resultado en el hilo principal, incluida
la lectura de pestañas. `open_before_service` cuenta las aperturas de la
base terminadas al llegar a ese punto de creación del servicio.
En frío, `create_to_start` mide el intervalo entre las llamadas
previas a crear e iniciar la actividad, incluida la construcción de la
interfaz. `first_pass_ns` marca el primer predibujo. `seen_ns` marca
la primera vez que el predibujo ve el prompt en la terminal seleccionada.
No es el instante exacto en que se leyó el PTY. `focus_ns` es la primera
observación del foco de ventana y `prompt_ns` exige ambos requisitos
simultáneamente. Los resúmenes de cada etapa se miden desde el lanzamiento.
Para obtener un intervalo se restan las marcas de una misma apertura.

Para verificar los cálculos con datos sintéticos ejecuta
`python3 tests/startup.py`. Para reproducir el informe descarga los
artefactos `nebula-terminal`, `nebula-benchmark` y `emulator-startup` de la
misma ejecución y extrae los tres archivos indicados. Desde el repositorio
en la revisión medida, el siguiente comando comprueba las bibliotecas
de ambas APK, el aislamiento del observador, el SHA-256 de la variante
medida, la revisión y las 120 muestras. No usa ADB.

```sh
python3 tests/startup.py app-debug.apk app-benchmark.apk startup.json "$(git rev-parse HEAD)"
```

## Medición Android de dibujo completo y reutilización de filas

El trabajo `android-performance` de Actions usa una instalación efímera
con dos shells. Consulta las [muestras y resultados de Android 15](cc5950d/README.md).
La vista conserva las listas de dibujo de grupos de cuatro filas con
`RenderNode`. Android gestiona la caché de glifos. El cursor se dibuja
aparte. Se descartan los grupos al cambiar la pestaña, la apariencia,
el tamaño o al separar la vista de la ventana. Las pestañas privadas y
el dibujo por software usan el camino directo.

El servicio continúa leyendo los PTY ocultos. Retiene la última pantalla
en formato binario y prepara el texto cuando se muestra. Los cambios de
directorio, tamaño, distribución y estado final siguen actualizando los
metadatos. La salida ordinaria evita preparar una escritura de estado
en cada cuadro.

## Tiempos por etapa al teclear y cambiar de pestaña

Actions ejecuta la misma prueba en dos emuladores x86_64 de Android 15.
`android-performance` comprueba la APK de depuración y `android-latency`
usa la variante `benchmark` con depuración desactivada. La instrumentación
de cada una se compila por separado. El ensayo comprueba el identificador
de la app, el indicador de depuración, la ausencia de depurador conectado,
la coincidencia de píxeles y el contenido de la terminal en el predibujo.
Los dos ejecutores pueden tener cargas distintas. Para comparar cambios,
usar series dentro de la misma ejecución y variante.

El reloj monotónico arranca justo antes de enviar la tecla a la vista.
Se registra cuándo termina la acción de teclado. En la prueba de eco se
identifica el cuadro que ya contiene el carácter añadido o borrado y se
calculan cinco intervalos a partir de las marcas de ese mismo cuadro.

| Campo en `latency.json` | Intervalo |
|---|---|
| `key_to_ready` | Envío de tecla hasta preparar el cuadro en el hilo de la PTY, incluida la respuesta de la shell |
| `queue` | Desde la preparación hasta la recepción en el hilo principal |
| `apply` | Actualización de la vista y la barra de estado en el hilo principal |
| `wait_predraw` | Fin de la actualización hasta la comprobación del contenido en el predibujo |
| `predraw_to_commit` | Predibujo hasta el aviso de envío del cuadro al sistema gráfico |

El tiempo de la acción de teclado (`dispatch`) puede solaparse con el
trabajo de la PTY. En el cambio de pestaña se mide el despacho, la
espera desde su fin hasta el predibujo y el envío. El ensayo de ventana
alterna cuatro bloques ABBA entre volver a aplicar el mismo indicador
de protección (`switch_reset`) y conservarlo (`switch_reuse`). Ambas
pestañas son normales y utilizan el mismo motor de dibujo. Una prueba
aparte cambia entre pestañas normales y privadas para verificar que la
protección se activa y desactiva cuando corresponde.

Cada serie incluye 32 muestras después del calentamiento. Un tiempo de
espera agotado invalida la ejecución. Los percentiles se calculan sobre
los tiempos individuales de cada intervalo y del total, sin sumarlos.
El ensayo empieza en la vista, excluye la entrada desde el teclado físico
y termina antes de conocer la presentación efectiva en la pantalla.

Cada artefacto incluye `performance.txt` con los nanosegundos originales
y `latency.json` con la revisión, la huella de la APK, la frecuencia del
panel y las medianas y percentiles 95 en ms. Para comprobar el analizador
y sus casos de error sin dispositivo se usa `python3 tests/latency.py`.
La instrumentación de tiempo de cuadros solo se activa desde el paquete
de prueba. El piloto interactivo se distribuye sin ese paquete.

Los [primeros resultados por etapa](341ca9f/README.md) separan el tiempo
de la shell, la espera en la interfaz y el dibujo en Android 15.

## Desplazamiento continuo

El desplazamiento mantiene juntas las mismas cuatro filas a medida que
cambia su posición en pantalla. La clave de cada grupo se calcula con la
fila visible menos el desplazamiento. Se comparan texto, columna, anchura,
colores, estilo y nueva posición antes de mover su lista de dibujo.
Cuando una fila cambia o un grupo entra parcialmente en la vista, se
vuelve a registrar el grupo. Los que salen de la ventana se descartan.
La memoria de dibujo sigue limitada al área visible de cada panel.

Los trabajos de rendimiento de Android ejecutan `seq 1 100000` y comparan
píxel por píxel seis posiciones después de desplazarse en ambos sentidos.
Se cubren la marca de color, el cursor, el límite de 2 000 filas con formato
y los desplazamientos de más de 65 535 filas. Se cuenta cuántos segmentos
se registran al mover las filas y al dibujar de nuevo la pantalla completa.

El ensayo de fluidez alterna la caché fija por pantalla (`screen`) con
la caché ligada al historial (`history`). Cada modo pasa una vez de la
posición 1 968 a la 2 032 y otra en sentido inverso, en orden ABBA.
Se pide una fila por llamada de animación de `Choreographer` y se verifica
el primer número de la vista en cada posición observada antes de dibujar.
La prueba termina cuando se envía el cuadro en la posición esperada.

| Campo en `latency.json` → `scroll` | Significado |
|---|---|
| `steps`, `merged` | Solicitudes enviadas y posiciones intermedias que nunca llegaron al predibujo |
| `skipped_tick_estimate` | Intervalos de refresco sin llamada de animación, estimados a partir de las marcas de tiempo y los Hz declarados por Android |
| `frames`, `late_frames` | Cuadros de la ventana con telemetría y cuántos superaron el plazo de Android según `FrameMetrics` |
| `lost_reports` | Informes que Android indica que se perdieron al entregar las métricas |
| `median_ms`, `p95_ms` | Tiempo total de los cuadros de la ventana durante las pasadas, incluido el resto de la interfaz |

Estas cifras miden etapas distintas y no se suman. Las pérdidas de informes
pueden sesgar los tiempos. El plazo de Android y las llamadas de animación
no determinan cuántos cuadros vio el usuario en pantalla. Faltan las trazas
de presentación y las pruebas en un panel físico a 60 y 120 Hz si lo admite.

## Reposo de diez minutos en emulación

Los trabajos android-idle-10 y android-idle de Actions abren la APK de
depuración en emuladores desechables x86_64 de Android 10 y 15.
Comprueban el foco, la notificación de servicio y el PID de la shell.
Tras diez segundos para estabilizar la interfaz, toman 21 muestras durante
600 segundos de reloj del dispositivo. En cada una se comprueban la ventana
en primer plano, la identidad de ambos procesos y que la shell sea hija de
la app. Al terminar, otra orden debe mostrar el PID de la misma shell.

El informe indica el PSS máximo observado y final del proceso principal
en KiB. La CPU se calcula a partir de los ticks de usuario y sistema
de cada proceso divididos por el tiempo y los ticks por segundo. Se usa
el porcentaje de un núcleo. El presupuesto provisional se cumple si el
PSS muestreado de la app se mantiene por debajo de 60 MiB y la media de
CPU de la app queda por debajo del 1 %. La shell se informa por separado.
Los muestreos con dumpsys pueden inducir trabajo en el proceso y omitir
picos entre observaciones. El emulador no permite estimar la descarga
de la batería física.

Los artefactos emulator-idle-29 y emulator-idle contienen idle.json.
Guarda cada archivo con el número de API correspondiente y extrae la
APK del artefacto nebula-terminal de la misma revisión. Para verificar
los cálculos sin conectar un dispositivo, ejecuta

~~~sh
python3 tests/idle.py
python3 android/tools/idle.py idle-29.json app-debug.apk "$(git rev-parse HEAD)" 29
python3 android/tools/idle.py idle-35.json app-debug.apk "$(git rev-parse HEAD)" 35
~~~

Solo se aceptan muestras con un desfase de hasta diez segundos sobre el
instante programado. Un incumplimiento del presupuesto queda reflejado en
`app_below_budget`. Se conserva la muestra incluso cuando el equipo
de medición es lento. Un informe incompleto o incoherente falla la prueba.

## Memoria, CPU y batería por ADB

El [recolector de solo lectura](../android/tools/device-metrics.py) necesita
Python 3.10+, ADB y un dispositivo seleccionado. No instala la app, envía
pulsaciones ni modifica ajustes. Funciona con una APK individual y con
acceso de ADB a los contadores de proceso. Si el fabricante bloquea esos
datos, registra la limitación. No actives root ni permisos adicionales.

Selecciona el canal instalado con `--channel`. Las opciones son `pilot`
para la [distribución del equipo](PILOT.md), `benchmark` para las métricas
de rendimiento, `debug` para el piloto de depuración y `release` para la
entrega. Abre Nebula con una sola shell sin carga. Mantén la pantalla
encendida y la terminal con el foco. Los ejemplos usan Bash desde la
raíz del repositorio. Ajusta las variables, el modelo de uso (`phone` o
`tablet`) y el refresco según el dispositivo. Usa la revisión de 40
caracteres de la compilación revisada, por ejemplo la primera línea de
`toolchain.txt` del kit de piloto. Conserva el instalador **firmado** exacto.
El SHA-256 de una copia sin firmar será distinto.

~~~bash
REVISION=$(head -1 primera/toolchain.txt)
identidad=(--channel pilot --apk piloto-primero.apk --commit "$REVISION")
equipo=(--form tablet --hz 60)
python3 android/tools/device-metrics.py smoke "${identidad[@]}" > acceso.json
python3 android/tools/check-metrics.py smoke acceso.json "${identidad[@]}"
~~~

La prueba de acceso dura cinco segundos. Las demás requieren ARM64 y
rechazan señales conocidas de emulación. El ABI, las propiedades del
sistema y la declaración del operador no prueban por sí solos que haya
hardware físico. Adjunta una [ficha por dispositivo](PRUEBA-ARM64.md).
La revisión, el refresco y el formato se declaran manualmente. El
recolector compara el SHA-256 del archivo local con el instalado al
principio y al final. Registra modelo, versión y SoC si está disponible.
Omite números de serie, rutas privadas, contenido de terminal y volcados.
Usa carpetas distintas para cada equipo y ejecución.

~~~bash
python3 android/tools/device-metrics.py idle "${identidad[@]}" "${equipo[@]}" > reposo.json
python3 android/tools/check-metrics.py idle reposo.json "${identidad[@]}"
~~~

En diez minutos se toman 21 muestras. La CPU se expresa como porcentaje
de un núcleo en el proceso principal. Se excluyen los procesos hijos.
Los picos de PSS pueden omitir picos breves. El [verificador sin conexión](../android/tools/check-metrics.py)
recalcula los resultados, comprueba el intervalo de 30 segundos con hasta
10 segundos de retraso y evalúa el objetivo provisional de menos de 60 MiB
y menos del 1 % de CPU. Un resultado `below_idle_budget: false` identifica
una desviación que se debe conservar.

### Energía

Usa ADB inalámbrico en una red de prueba de confianza, sin alimentación
externa. Haz dos ensayos de 30 minutos en el mismo dispositivo con igual
brillo, red, modo de energía, orientación y refresco. Empieza en reposo.

~~~bash
python3 android/tools/device-metrics.py energy-idle "${identidad[@]}" "${equipo[@]}" > bateria-reposo.json
~~~

Deja que la batería vuelva a una temperatura inicial comparable.
Desde 0.4.28 la segunda serie usa el [generador de salida](DOCTOR.md#carga-de-salida)
de Rust. En una pestaña de prueba de Nebula, desde HOME, ejecuta

~~~sh
neb doctor --load carga.jsonl
~~~

Al ver las primeras líneas, espera unos cinco segundos. Inicia la medición
desde el ordenador dentro del primer minuto y deja la terminal en primer
plano hasta que aparezca «Carga OK». La prueba de 32 minutos emite 1 920 000
líneas y termina sola. No cierres la sesión al terminar los 30 minutos de ADB.

~~~bash
python3 android/tools/device-metrics.py energy-load "${identidad[@]}" "${equipo[@]}" > bateria-carga.json
~~~

Exporta `carga.jsonl` desde Archivos cuando haya terminado el generador.
Guarda los tres informes juntos y revisa la cobertura desde el ordenador.

~~~bash
python3 android/tools/check-metrics.py energy bateria-reposo.json \
  --load bateria-carga.json --workload carga.jsonl "${identidad[@]}"
~~~

La serie de carga v3 registra el reloj del dispositivo antes y después
de cada muestra. El verificador cruza esos intervalos con los tiempos de
escritura medidos con CLOCK_BOOTTIME. Exige un segundo de margen en cada
extremo, las 1 920 ráfagas en plazo y que los relojes sean coherentes.
Los ensayos anteriores con el bucle externo de seq carecen de estos tiempos.
Consérvalos por separado. Para una comparación v3 hay que repetir la serie
de carga. Los formatos de reposo y de la prueba de acceso se conservan.

El verificador exige 61 muestras por serie, el mismo perfil y una
diferencia inicial de hasta 2 °C como criterio provisional de comparación.
Rechaza contadores de carga que aumenten o sin resolución suficiente.
La tasa adicional en µAh por hora es la diferencia entre las tasas
observadas del dispositivo entero, incluidos pantalla y red. Puede ser
negativa por variación entre ensayos. La temperatura es la de la batería.
Confirma manualmente que se mantuvieron la carga, el mismo equipo físico
y las condiciones de pantalla y red. Los informes JSON permiten comprobar
la coherencia de los datos y no certifican su origen.

### Ensayo breve de salida en emuladores

En Android 10 y 15, después de medir diez minutos de reposo, CI conserva
la shell y ejecuta el ensayo de 60 segundos. Toma seis muestras de PSS y
CPU del proceso principal, aproximadamente en los segundos 4, 14, 24,
34, 44 y 54. La CPU corresponde al intervalo entre la primera y la última
muestra. Se comprueban el inicio de ambos procesos, el identificador de
la revisión, el SHA-256 de la APK, la huella del informe y la respuesta
del mismo PID al terminar. Estas cifras describen los emuladores. El
presupuesto de reposo se evalúa solo sobre sus 21 muestras originales.

Para revisar un artefacto descomprimido en el directorio actual se
necesitan el instalador de depuración de esa ejecución, la revisión y
el nivel de API correspondiente.

~~~sh
python3 android/tools/idle.py idle.json app-debug.apk "$REVISION" 35 --load .
~~~

La [prueba de Linux](../tests/output_load.py) comprueba todos los bytes,
incluidos los retornos de carro añadidos por la PTY, y detiene el proceso
del control negativo para verificar el rechazo de un segundo perdido.
Puedes repetir la serie completa en una carpeta nueva con

~~~sh
cargo build --release --locked
python3 tests/output_load.py --long --save prueba-carga
python3 android/tools/check-load.py prueba-carga/lines.jsonl --seconds 1920 --os linux --arch x86_64
~~~

## Verificación de herramientas en Linux ARM64

El trabajo `linux-arm64` genera el artefacto `neb-linux-arm64` en Ubuntu
24.04 ARM64. Ejecuta la CLI de Linux, incluidas las pruebas de PTY,
100 reconexiones, tareas simultáneas, proyectos, editor, Git y Python del
anfitrión. El ejecutable de Linux necesita un sistema GNU/Linux compatible.
Para Android se instala la APK.

Al preparar una sesión Android, el núcleo verifica el catálogo de Git y
Python una vez por proceso. La versión 0.4.16 usa RustCrypto `sha2` 0.11.3
también para esta comprobación y reutiliza un búfer de 64 KiB por grupo.
La biblioteca selecciona la ruta acelerada cuando detecta la extensión
SHA2 del procesador ARM64 y cuenta con una implementación por software.
El manifiesto sigue usando SHA-256 y 64 caracteres hexadecimales en minúscula.

Para repetir la comparación desde la raíz del proyecto en Linux descarga
`nebula-unsigned-repeat` de la misma ejecución. Extrae el ZIP en un
directorio nuevo junto al repositorio y utiliza Rust 1.101.0.

```sh
git worktree add --detach ../base-nebula e58f47df52517199d8d2002ee6c866bff4474fb6
(cd ../nebula-unsigned-repeat && sha256sum -c app-release-unsigned.apk.sha256)
python3 tests/tool_startup.py --baseline ../base-nebula \
  --apk ../nebula-unsigned-repeat/app-release-unsigned.apk --output verification.json
```

La [prueba](../tests/tool_startup.py) extrae 49 archivos de ARM64 en un
directorio temporal, sin ejecutarlos. Compila dos clientes Linux con el
mismo catálogo y cronometra procesos completos de `neb tool verify`. Incluye
la creación del proceso, el bloqueo, la lectura y la comprobación de todos
los archivos. Descarta el primer bloque y alterna referencia, candidata,
candidata y referencia durante 15 bloques. Conserva las 30 muestras por
versión en nanosegundos y calcula la mediana y el p95 por rango superior.
La caché de archivos está caliente. Después modifica por separado el último
byte de tres copias temporales y exige que ambos clientes identifiquen cada
archivo alterado y acepten de nuevo el catálogo restaurado.

`runner.txt` identifica arquitectura, compilador, revisiones y la extensión
anunciada por Linux. `verification.json` identifica los bytes medidos y la
APK. La comparación solo describe el trabajo del verificador en ese
ejecutor. Para evaluar el arranque hasta el primer eco de la shell hay que
medir la aplicación completa en Android.
