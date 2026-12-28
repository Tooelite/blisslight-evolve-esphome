#!/bin/sh
set -eu

umask 077

UPSTREAM_REPOSITORY=https://github.com/openshwprojects/BekenEmulator.git
UPSTREAM_COMMIT=8b462686bb638d8a378c8f2f32b746cea8af7787
case $0 in
    */*)
        SCRIPT_DIR=${0%/*}
        [ -n "$SCRIPT_DIR" ] || SCRIPT_DIR=/
        ;;
    *) SCRIPT_DIR=. ;;
esac
SCRIPT_DIR=$(CDPATH='' cd -- "$SCRIPT_DIR" && pwd -P)
. "$SCRIPT_DIR/preflight.sh"
TMP_DIR="$SCRIPT_DIR/emulator-tmp"
DIRECTORY="$TMP_DIR/BekenEmulator"
PATCH="$SCRIPT_DIR/patches/bk7231n-app-only.patch"
JOBS=${JOBS:-2}
FORCE=0
APP_IMAGE=
STAGING=
BUILD_DIR=$DIRECTORY

cleanup_staging() {
    status=$?
    trap - EXIT
    if [ "$status" -ne 0 ] && [ -n "$STAGING" ] && [ -d "$STAGING" ] && [ ! -L "$STAGING" ]; then
        rm -rf -- "$STAGING"
    fi
    exit "$status"
}
trap cleanup_staging EXIT

usage() {
    printf '%s\n' \
        'Usage:' \
        '  setup.sh [--app-image /path/to/image] [--jobs N] [--force]' \
        '' \
        'Builds in the fixed scripts/emulator/emulator-tmp directory. An absent' \
        'BekenEmulator checkout is cloned into an owned staging directory, patched,' \
        'built, and then moved into place; an existing checkout is rebuilt without' \
        'changing its source. The local config.yaml is created or updated idempotently.' \
        '--force passes -B to make.'
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --app-image)
            [ "$#" -ge 2 ] || { usage >&2; exit 2; }
            APP_IMAGE=$2
            shift 2
            ;;
        --jobs)
            [ "$#" -ge 2 ] || { usage >&2; exit 2; }
            JOBS=$2
            shift 2
            ;;
        --force)
            FORCE=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            usage >&2
            exit 2
            ;;
    esac
done

case "$JOBS" in
    ''|*[!0-9]*|0) printf 'error: jobs must be a positive integer\n' >&2; exit 2 ;;
esac
CXX_COMMAND=${CXX:-g++}
# Make expands CXX as words. Check its executable word without evaluating it.
CXX_COMMAND=${CXX_COMMAND%%[[:space:]]*}
if [ -z "$CXX_COMMAND" ]; then
    printf 'error: CXX must name a compiler executable\n' >&2
    exit 2
fi
if [ ! -e "$DIRECTORY" ] && [ ! -L "$DIRECTORY" ]; then
    NEW_CHECKOUT=1
    emulator_require_commands \
        python3 flock make "$CXX_COMMAND" grep mkdir chmod uname \
        git mktemp mv rm || exit 1
else
    NEW_CHECKOUT=0
    emulator_require_commands \
        python3 flock make "$CXX_COMMAND" grep mkdir chmod uname || exit 1
fi
emulator_require_yaml || exit 1

# The Python lifecycle takes the same advisory lock on this inode. Setup,
# start, and stop cannot overlap; setup also refuses every existing runtime.
exec 9<"$SCRIPT_DIR/emulator_lamp.py"
flock -x 9
python3 "$SCRIPT_DIR/emulator_lamp.py" _check-idle

if [ -L "$TMP_DIR" ]; then
    printf 'error: emulator-tmp must not be a symlink\n' >&2
    exit 1
fi
mkdir -p "$TMP_DIR"
chmod 700 "$TMP_DIR"

if [ -e "$DIRECTORY" ] || [ -L "$DIRECTORY" ]; then
    if [ -L "$DIRECTORY" ] || [ ! -d "$DIRECTORY" ]; then
        printf 'error: existing emulator checkout is invalid\n' >&2
        exit 1
    fi
    [ -f "$DIRECTORY/src/beken/beken_app_only.cpp" ] || {
        printf 'error: existing tree does not contain the app-only loader\n' >&2
        exit 1
    }
else
    if [ "$NEW_CHECKOUT" -ne 1 ]; then
        emulator_require_commands git mktemp mv rm || exit 1
    fi
    STAGING=$(mktemp -d "$TMP_DIR/.BekenEmulator.new.XXXXXX")
    BUILD_DIR=$STAGING
    git clone --no-checkout "$UPSTREAM_REPOSITORY" "$STAGING"
    git -C "$STAGING" checkout --detach "$UPSTREAM_COMMIT"
    git -C "$STAGING" apply --check "$PATCH"
    git -C "$STAGING" apply "$PATCH"
fi

MAKE_FLAGS=
[ "$FORCE" -eq 0 ] || MAKE_FLAGS=-B
# MAKE_FLAGS is intentionally a single optional word: either empty or -B.
# shellcheck disable=SC2086
make -C "$BUILD_DIR" $MAKE_FLAGS -j"$JOBS" cli tests
"$BUILD_DIR/bekensim" --help 2>&1 | grep -q -- '--app-only'

if [ -n "$STAGING" ]; then
    if [ -e "$DIRECTORY" ] || [ -L "$DIRECTORY" ]; then
        printf 'error: emulator checkout appeared during setup; refusing to replace it\n' >&2
        exit 1
    fi
    mv -T -- "$STAGING" "$DIRECTORY"
    STAGING=
fi

if [ -n "$APP_IMAGE" ]; then
    python3 "$SCRIPT_DIR/emulator_lamp.py" _register --emulator "$DIRECTORY/bekensim" --app-image "$APP_IMAGE"
else
    python3 "$SCRIPT_DIR/emulator_lamp.py" _register --emulator "$DIRECTORY/bekensim"
fi
trap - EXIT
printf 'Emulator setup, build, and local configuration completed.\n'
