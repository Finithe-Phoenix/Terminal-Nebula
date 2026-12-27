# Prueba local. Usa una carpeta nueva y no modifica las tareas del usuario.
set -eu
umask 077
unset CDPATH
case "${HOME:-}" in /*) ;; *) echo "Falta HOME absoluto" >&2; exit 2 ;; esac
cd "$HOME"
mkdir nebula-estado-0430
cd nebula-estado-0430
export NEBULA_HOME="$PWD/datos"
neb new demo
neb status demo --json > lista.json
neb run demo sh -c 'exit 0'
neb status demo --json > previa.json
# Otro proceso consulta el estado antes de que termine el comando.
code=0
neb run demo sh -c '
    echo una >> veces
    neb status demo --json > activa.json || exit 1
    exit 17
' || code=$?
test "$code" = 17
neb status demo --json > final.json
test "$(cat veces)" = una
neb status demo
