# Ejecutar en dos terminales normales con "sh equipo.sh preparar" y "sh equipo.sh revisar".
# Usa solo una carpeta de ensayo nueva en HOME. Conserva los datos para su revisión.
set -eu
umask 077
case "${HOME:-}" in /*) ;; *) echo "Falta HOME absoluto" >&2; exit 2 ;; esac
case "${1:-}" in preparar|revisar) ;; *) echo "Uso: sh equipo.sh preparar|revisar" >&2; exit 2 ;; esac
for tool in neb git python3 sh tr; do command -v "$tool" >/dev/null; done
unset CDPATH GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_COMMON_DIR
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
cd "$HOME"
lab="$PWD/nebula-lab-0422"
export NEBULA_HOME="$lab/estado"
if [ "$1" = preparar ]; then
    mkdir "$lab" || { echo "Se necesita una carpeta de prueba nueva. Se conserva la existente." >&2; exit 1; }
    cd "$lab"
    mkdir codigo pruebas salida
    (cd codigo && neb new repo)
    (cd pruebas && neb new datos)
    (cd salida && neb new control)
    neb run repo git init -q -b main
    printf '%s\n' nebula | tr a-z A-Z > codigo/marca.txt
    neb run repo git add marca.txt
    neb run repo git -c user.name=Prueba -c user.email=equipo@example.invalid \
        -c core.hooksPath=/dev/null -c commit.gpgSign=false commit -q -m "Prueba local"
    neb run datos python3 -I -c '
import sqlite3
with sqlite3.connect("prueba.sqlite") as c:
    c.execute("create table prueba(valor integer)")
    c.execute("insert into prueba values (?)", (42,))
'
    code=0
    neb run control sh -c 'echo una > veces.txt; exit 17' || code=$?
    test "$code" = 17
    echo 'PREPARADO · Abre otra pestaña y ejecuta sh equipo.sh revisar'
else
    test -d "$lab" && test ! -L "$lab" || exit 1
    cd "$lab"
    test -f estado/sessions/tasks.sqlite3
    test "$(git -C codigo show HEAD:marca.txt)" = NEBULA
    test "$(cat salida/veces.txt)" = una
    neb list | python3 -I -c '
import os, sqlite3, sys
rows=[line.rstrip("\n").split("\t") for line in sys.stdin][1:]
if len(rows)!=3 or any(len(r)!=4 for r in rows):
    sys.exit("Lista de tareas incompleta")
folders={"repo":"codigo","datos":"pruebas","control":"salida"}
if {r[0]:r[1] for r in rows}!={"repo":"0","datos":"0","control":"17"}:
    sys.exit("Los códigos de salida cambiaron")
for name, code, duration, cwd in rows:
    if not duration.endswith("ms") or not duration[:-2].isdigit() or not cwd.endswith("/"+folders[name]+chr(34)):
        sys.exit("Ruta o tiempo no válido")
with sqlite3.connect("file:pruebas/prueba.sqlite?mode=ro", uri=True) as db:
    if db.execute("select valor from prueba").fetchall()!=[(42,)]:
        sys.exit("Datos inesperados")
print("EQUIPO OK · Git, SQLite y estados 0, 0, 17")
'
fi
