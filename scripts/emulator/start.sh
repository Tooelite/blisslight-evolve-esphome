#!/bin/sh
set -eu

case $0 in
    */*)
        SCRIPT_DIR=${0%/*}
        [ -n "$SCRIPT_DIR" ] || SCRIPT_DIR=/
        ;;
    *) SCRIPT_DIR=. ;;
esac
SCRIPT_DIR=$(CDPATH='' cd -- "$SCRIPT_DIR" && pwd -P)
. "$SCRIPT_DIR/preflight.sh"
[ "$#" -eq 0 ] || {
    printf 'error: start.sh takes no arguments; edit config.yaml\n' >&2
    exit 2
}
emulator_require_commands python3 || exit 1
emulator_require_yaml || exit 1
exec python3 "$SCRIPT_DIR/emulator_lamp.py" start
