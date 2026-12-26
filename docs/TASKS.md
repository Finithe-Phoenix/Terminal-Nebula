# Consultar resultados desde otra terminal

Desde Nebula 0.4.23, Android y Linux admiten `neb list --json`. La consulta
usa la misma base local que `neb list`. Funciona entre procesos que comparten
el directorio de estado. Una pestaña privada rechaza el acceso.

## Primer ejemplo

En una pestaña normal, desde un directorio de prueba, elige un nombre de
tarea nuevo y ejecuta las dos líneas.

~~~sh
neb new ejemplo
neb run ejemplo sh -c 'exit 17'
~~~

En otra pestaña consulta el resultado con Python. La consulta puede hacerse
después de cerrar la primera pestaña.

~~~sh
neb list --json | python3 -c 'import json,sys; print(next(t["exit_code"] for t in json.load(sys.stdin)["tasks"] if t["name"]=="ejemplo"))'
~~~

Debe aparecer `17`. La salida completa de la consulta tiene esta forma.
La carpeta y la duración cambian según el equipo.

~~~json
{"schema":1,"tasks":[{"name":"ejemplo","cwd":"/home/dev","exit_code":17,"elapsed_ms":4}]}
~~~

## Contrato para scripts

- Comprueba que la consulta haya terminado correctamente y que `schema` valga 1.
  La salida estándar contiene un documento JSON UTF-8 seguido de un salto
  de línea. Los errores se escriben por separado. Sin tareas, `tasks` es
  una lista vacía.
- Las tareas se ordenan por nombre ASCII. Cada entrada incluye `name`, la
  carpeta actual `cwd`, el último código guardado `exit_code` y su duración
  en milisegundos enteros `elapsed_ms`. Si aún no existe resultado, ambos
  valores son `null`. Una duración de cero es válida. Tras `neb cd`, la
  carpeta puede diferir de la usada por la última orden.
- Las rutas que no admiten UTF-8 se devuelven con `cwd` a `null` y un
  campo adicional `cwd_bytes` con sus bytes originales de 0 a 255.
  En Python puedes obtener la ruta binaria con `bytes(t["cwd_bytes"])`.
- El informe refleja el último resultado guardado. Mientras se ejecuta
  una nueva orden puede aparecer el resultado anterior. Para saber si
  una orden concreta terminó, espera también a su proceso. Para las
  shells vivas de Linux consulta [neb session list](SESSIONS.md).
- Los comandos y su salida quedan fuera del informe. Los nombres y rutas
  pueden revelar información del proyecto. Revisa los datos antes de
  compartirlos y evita interpretar estos campos como código.

La lectura valida todas las entradas y termina la consulta SQLite antes de
entregar el informe. Una tubería lenta deja libres a los escritores. La
[prueba en Linux](../tests/task_json.py) comprueba el límite de 1 024 tareas,
una lectura detenida y un cambio simultáneo desde otro proceso.

## Ejercicio con Git, Python y SQLite

Revisa [equipo.sh](../examples/equipo.sh) y guarda una copia en tu
directorio personal. En Android utiliza [Archivos](FILES.md) para importarlo.
En Linux asegúrate de tener `neb`, Git y Python 3 con SQLite en PATH.
El ejercicio guarda sus tareas en una base separada dentro de
`~/nebula-lab-0423` y rechaza una carpeta existente al preparar.

1. Ejecuta `sh "$HOME/equipo.sh" preparar` en una terminal normal.
2. Cuando aparezca `PREPARADO`, abre otra y ejecuta
   `sh "$HOME/equipo.sh" revisar`.
3. Busca `EQUIPO OK`. Se comprueban tres tareas, sus rutas, sus tiempos,
   los resultados 0, 0 y 17, el contenido del commit local, un valor de
   SQLite y una marca que solo debe haberse escrito una vez.

La revisión se puede repetir y los archivos de prueba se conservan.
