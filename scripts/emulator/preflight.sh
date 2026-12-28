# Shared dependency checks for the emulator entry points.
# This file is sourced, not executed.

emulator_require_commands() {
    missing=
    for command_name in "$@"; do
        if [ -z "$command_name" ] || ! command -v "$command_name" >/dev/null 2>&1; then
            if [ -n "$missing" ]; then
                missing="$missing, "
            fi
            missing="$missing${command_name:-<empty>}"
        fi
    done
    if [ -n "$missing" ]; then
        printf 'error: missing required command(s): %s\n' "$missing" >&2
        printf 'See docs/emulator-setup.md#prerequisites for the required tools.\n' >&2
        return 1
    fi
    return 0
}

emulator_require_yaml() {
    if ! python3 -c 'import yaml' >/dev/null 2>&1; then
        printf 'error: missing required Python module: yaml (PyYAML)\n' >&2
        printf 'Install python3-yaml or use a Python environment with PyYAML; see docs/emulator-setup.md#prerequisites.\n' >&2
        return 1
    fi
    return 0
}
