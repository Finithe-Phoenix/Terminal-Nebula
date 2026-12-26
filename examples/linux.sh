# Prueba local de una cadena de herramientas. Conserva solo datos de ejemplo.
set -eu
umask 077
export LC_ALL=C
unset CDPATH
neb linux --check cat cmp cut git grep mkdir python3 sed sha256sum sort tar tr uniq
neb linux git --version
neb linux python3 -V
case "${HOME:-}" in /*) ;; *) echo "Falta HOME absoluto" >&2; exit 2 ;; esac
dir="$HOME/nebula-linux-0429"
neb linux mkdir "$dir" || { echo "Usa una instalación de prueba con la carpeta libre" >&2; exit 1; }
cd "$dir"
printf '%s\n' 'api ok' 'ui error' 'api error' 'ui error' > 'build log'
neb linux grep ' error$' 'build log' | neb linux cut -d ' ' -f 1 |
    neb linux sort | neb linux uniq | neb linux tr a-z A-Z |
    neb linux sed 's/^/FAIL /' > fallos
printf '%s\n' 'FAIL API' 'FAIL UI' > esperado
neb linux cmp fallos esperado
neb linux tar -cf entrega.tar fallos
neb linux mkdir destino
(cd destino && neb linux tar -xf ../entrega.tar)
neb linux cmp fallos destino/fallos
neb linux sha256sum destino/fallos
neb linux cat destino/fallos
rc=0
neb linux grep ausente fallos || rc=$?
test "$rc" = 1
neb linux python3 -I -c 'from pathlib import Path; assert Path("destino/fallos").read_bytes()==b"FAIL API\nFAIL UI\n"'
printf 'NATIVE-OK grep=%s\n' "$rc"
