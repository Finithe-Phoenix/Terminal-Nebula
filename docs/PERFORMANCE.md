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
  Al cerrar quedaron cero hijos. Android admite actualmente seis
  pestañas por servicio y hasta cuatro paneles visibles.
- Los resultados describen una sola máquina. Al comparar versiones hay
  que repetir el ensayo en el mismo equipo y conservar las muestras.

## Lo que falta para cerrar H18

Medir en una APK de rendimiento sin depurador. Registrar el tiempo desde
el evento de teclado hasta el cuadro con el eco y, por separado, su
presentación en pantalla. Repetir para un cambio de panel con marcadores
distintos por sesión. Comparar antes y después del cambio en el dibujo,
con la misma resolución, frecuencia de refresco y contenido.

Aplicar los [presupuestos de rendimiento](../ROADMAP.md) y el
[protocolo físico](PRUEBA-ARM64.md). Probar desplazamiento, búsqueda
y reconexión con 100 000 líneas conservadas y medir por separado
20 sesiones bajo presión de memoria. Registrar PSS, CPU, consumo,
temperatura y cuadros perdidos. H18 sigue abierto.
