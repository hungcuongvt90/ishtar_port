#!/bin/sh
# Stable entry point; release labels belong to output metadata.
set -eu
umask 077
export LC_ALL=C
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export PYTHONPATH="$src"
case "${1-}" in
    --base)
        shift
        exec python3 -Bu "$src/builder.py" "$@"
        ;;
    cn|gl|mi|all)
        exec python3 -Bu "$src/builder.py" "$@"
        ;;
    --release) shift ;;
esac
exec python3 -Bu "$src/release.py" "$@"
