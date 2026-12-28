#!/bin/sh
set -eu

UPSTREAM_REPOSITORY=https://github.com/openshwprojects/BekenEmulator.git
UPSTREAM_COMMIT=8b462686bb638d8a378c8f2f32b746cea8af7787
SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
REPO_ROOT=$(CDPATH='' cd -- "$SCRIPT_DIR/../.." && pwd -P)
PATCH="$SCRIPT_DIR/patches/bk7231n-app-only.patch"
MODE=
DIRECTORY=
JOBS=${JOBS:-2}
FORCE=0

usage() {
    cat <<'EOF'
Usage:
  setup.sh --new-dir /absolute/external/new-directory [--jobs N] [--force]
  setup.sh --existing-dir /absolute/patched-source [--jobs N] [--force]

--new-dir clones the pinned upstream, applies the app-only patch and builds.
--existing-dir only builds an existing patched tree; it never changes source,
cleans, stashes, resets or applies the patch. --force passes -B to make.
Both modes register the binary privately so start.sh needs no export.
Missing configuration is created automatically; repeated setup is idempotent.
EOF
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --new-dir|--existing-dir)
            [ -z "$MODE" ] || { usage >&2; exit 2; }
            MODE=$1
            [ "$#" -ge 2 ] || { usage >&2; exit 2; }
            DIRECTORY=$2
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

if [ -z "$MODE" ] || [ -z "$DIRECTORY" ]; then
    usage >&2
    exit 2
fi
case "$DIRECTORY" in
    /*) ;;
    *) printf 'error: directory must be absolute\n' >&2; exit 2 ;;
esac
case "$JOBS" in
    ''|*[!0-9]*|0) printf 'error: jobs must be a positive integer\n' >&2; exit 2 ;;
esac
case "$REPO_ROOT" in
    /) printf 'error: could not determine repository root\n' >&2; exit 2 ;;
esac
case "$DIRECTORY" in
    "$REPO_ROOT"|"$REPO_ROOT"/*)
        printf 'error: emulator source and build directory must stay outside the repository\n' >&2
        exit 2
        ;;
esac

if [ "$MODE" = --new-dir ]; then
    [ ! -e "$DIRECTORY" ] || { printf 'error: new directory already exists\n' >&2; exit 1; }
    git clone --no-checkout "$UPSTREAM_REPOSITORY" "$DIRECTORY"
    git -C "$DIRECTORY" checkout --detach "$UPSTREAM_COMMIT"
    git -C "$DIRECTORY" apply --check "$PATCH"
    git -C "$DIRECTORY" apply "$PATCH"
else
    [ -d "$DIRECTORY" ] || { printf 'error: existing source directory not found\n' >&2; exit 1; }
    [ -f "$DIRECTORY/src/beken/beken_app_only.cpp" ] || {
        printf 'error: existing tree does not contain the app-only loader\n' >&2
        exit 1
    }
fi

MAKE_FLAGS=
[ "$FORCE" -eq 0 ] || MAKE_FLAGS=-B
# MAKE_FLAGS is intentionally a single optional word: either empty or -B.
# shellcheck disable=SC2086
make -C "$DIRECTORY" $MAKE_FLAGS -j"$JOBS" cli tests
"$DIRECTORY/bekensim" --help 2>&1 | grep -q -- '--app-only'
python3 "$SCRIPT_DIR/emulator_lamp.py" _register --emulator "$DIRECTORY/bekensim"
printf 'Emulator setup, build, and private user registration completed.\n'
