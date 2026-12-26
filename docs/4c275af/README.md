# Nebula 0.4.16 · Qué tarda en abrir una terminal

Abre [Nebula.html](Nebula.html) en un navegador para explorar las dos
series. Funciona sin conexión. Para comparar medianas y p95 usa los
selectores de inicio, revisión y etapa. Las mediciones proceden de Android
15 x86_64 emulado con renderizado acelerado y depuración desactivada.

**Se mantiene el dibujo inmediato.** El experimento de aplazar el
primer cuadro vacío solo se ejecuta en la variante de medición. El código
interactivo del [piloto 322f564](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/main/docs/322f564/README.md)
sigue vigente. Este paquete contiene las evidencias de las pruebas.
No se distribuyen instaladores adicionales ni credenciales.

| Serie | Frío inmediato | Frío aplazado | Retorno inmediato | Retorno tras inicio aplazado |
|---|---:|---:|---:|---:|
| [1882b3d](first.json) | 559,53 / 718,58 | 559,86 / 821,51 | 88,01 / 103,29 | 88,47 / 113,45 |
| [4c275af](startup.json) | 493,92 / 552,30 | 499,59 / 589,62 | 85,24 / 120,79 | 87,05 / 104,14 |
| Ambas | 524,82 / 672,90 | 534,85 / 635,97 | 86,13 / 116,19 | 87,38 / 105,79 |

Cada celda indica mediana / percentil 95 en ms. Se usaron 30 aperturas
por celda en cada serie y 60 en el conjunto. Las cuatro cifras combinadas
se recalcularon a partir de las muestras individuales. El percentil de
rango superior corresponde al dato 29 de 30 o al 57 de 60. La distribución
cambia entre ejecutores. Aunque el p95 combinado de arranque en frío fue
menor en el experimento, en cada serie por separado fue mayor. No hay una
ventaja consistente. El objetivo de arranque en frío exige un p95 inferior
a 500 ms. Ambos modos lo excedieron. El objetivo de 150 ms para el retorno
se cumplió en ambas series. El retorno nunca aplaza el dibujo.

## Qué ocurre entre la apertura y el primer cuadro

Al aplazar el primer dibujo en frío el prompt se observó a los 466,35 ms
de mediana frente a 510,30 ms con dibujo inmediato. El foco de ventana se
observó a los 508,78 ms frente a 467,32 ms. El primer predibujo con prompt
precedió al foco en 57 de 60 aperturas aplazadas y en siete inmediatas.
El foco y el prompt son requisitos conjuntos. La prueba también exige
que el cuadro se haya entregado al sistema gráfico y valida una orden
desde teclado después de cronometrar. En los 120 retornos se comprobaron
la variable local y los procesos originales.

Una observación en el predibujo puede ser posterior a la salida de la
shell. El panel físico también puede presentar el cuadro tras su envío.
Queda pendiente medir ambos extremos en un teléfono y una tableta ARM64.

[Primera ejecución de Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51929555191)
· [Segunda ejecución](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51931676077)
· [Método](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/4c275af/docs/PERFORMANCE.md)

## Repetir los cálculos

Con Python 3.11 o posterior, desde este directorio ejecuta los comandos
siguientes. El segundo recalcula los intervalos de la segunda serie. El
tercero regenera el informe y escribe los tiempos del cuadro, el foco y
el prompt, en ese orden. Los campos de duración usan milisegundos.

```sh
python3 ../../tests/startup.py
python3 intervals.py
python3 report.py
```

Para comprobar las dos APK descarga de la segunda ejecución los artefactos
`nebula-terminal` y `nebula-benchmark` y coloca las APK en el directorio
actual. El siguiente comando revisa el SHA-256 de la variante de medición,
los 102 binarios nativos comunes y el aislamiento del observador.

```sh
python3 ../../tests/startup.py app-debug.apk app-benchmark.apk startup.json 4c275afb39b624d050935bd4d5b3b395e9b15803
```

Los [hashes de los artefactos](artifacts.sha256) se refieren a los
archivos externos de Actions. Para la primera serie se utilizó el
mismo protocolo en la revisión 1882b3d. Consulta los
[intervalos iniciales](first-intervals.json) y los [de la repetición](intervals.json).

## Integridad y estabilidad

- El [ensayo de diez minutos en Linux x86_64](linux-stress.txt) completó
  420 tareas en veinte repositorios de prueba, con 400 reconexiones y
  21 comprobaciones de integridad de SQLite. Se incluye el
  [script de reproducción](linux-stress.py). El binario fue idéntico en
  322f564, 1882b3d y 4c275af. No se ensayó acceso multiusuario.
- El [ejecutor ARM64 de Linux](runner.txt) completó las [pruebas de la CLI](native.txt).
  La [verificación de archivos](verification.json) tuvo medianas de 38,89 ms
  en e58f47d y 11,17 ms en 4c275af. Es una medición independiente de Android.
- En 1882b3d pasaron las aperturas, pero fallaron dos trabajos independientes.
  Se documentan las [incidencias y sus nuevos controles](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/4c275af/docs/1882b3d/README.md).
  En 4c275af las [pruebas del núcleo](history-unit.txt) y los emuladores
  [Android 10](history-29.txt) y [Android 15](history-35.txt) comprobaron
  una búsqueda en 100 000 líneas, la compactación, el desplazamiento de
  500 filas y la reconexión. En los dos emuladores el desplazamiento
  medido después de la animación coincidió con el primero. El cambio de
  distancia al variar la altura se reprodujo en el ensayo unitario.
- Dos compilaciones de 4c275af produjeron el [mismo paquete sin firmar](reproducible.json).
  Se comprobó la [actualización](installation.txt) con [firmas temporales](release-signatures.json).
  El responsable del producto aún debe custodiar la firma estable.
- En la segunda serie los 20 trabajos terminaron correctamente. Se repitió
  el trabajo de copia por una desconexión de ADB al descargar el documento.
  El nuevo intento verificó el archivo de origen y transfirió la copia
  cifrada. Tras reinstalar en [Android 15](backup-35.txt) y restaurar en
  [Android 10](backup-29.txt) se recuperaron los tres paneles y coincidió
  el SHA-256 de los datos. El archivo cifrado midió 1 051 070 bytes.
  Los registros de cierre y de falta de respuesta quedaron vacíos.

El siguiente paso de validación requiere dispositivos Android ARM64
físicos. Quedan por medir la entrada con teclado, el consumo, el uso
sostenido de ocho horas y el rendimiento en el dispositivo real.
