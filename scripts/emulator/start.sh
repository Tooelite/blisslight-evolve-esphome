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
emulator_require_commands python3 || exit 1
exec python3 "$SCRIPT_DIR/emulator_lamp.py" start "$@"
