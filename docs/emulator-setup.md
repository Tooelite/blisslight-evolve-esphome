
This guide builds the pinned BekenEmulator baseline with the strict BK7231N app-only loader and controls it through a small YAML reader and argument-free start/stop scripts.

**Scope:** these scripts establish loader acceptance, process startup, limits, sandboxing, and cleanup. They do not establish an ESPHome API exchange, device info, entities, state updates, fog/laser/motor control, button behavior, bootloader/OTA behavior, radio performance, or physical hardware acceptance. `publish` and a real-client `status` remain separate roadmap steps; a live PID is not lamp functionality.

## Prerequisites

- Linux with a POSIX-compatible `/bin/sh`, Python 3 with its standard library, and the adjacent `preflight.sh`, `emulator_run.py`, and `config.example.yaml` files. PyYAML is not required.
- For start, GNU `timeout` and Bubblewrap at `/usr/bin/bwrap`. Stop needs only Python 3 and the shell.
- For setup, `flock`, GNU Make, a C++ compiler supported by the upstream Makefile, `grep`, `mkdir`, `chmod`, and `uname`; a new checkout also needs `git`, `mktemp`, `mv`, and `rm`.
- Network access only when explicitly running `setup.sh` with an absent checkout so it can clone the pinned upstream repository.
- For start, a mandatory `config.yaml` whose `app_image` names an approved BK7231N app container owned by the user with mode `600`; a repo-internal image must stay inside ignored `emulator-tmp/`.

The compiler defaults to `g++`. If `CXX` is set, its first word is checked as the compiler executable. Setup reports missing commands for the selected build path before locking or changing files. Start checks Python and `timeout`; the runner separately validates Bubblewrap, the input, and the emulator. No entry point installs packages.

## Files and local state

```text
scripts/
├── .gitignore                     # ignores local configs and emulator-tmp/
└── emulator/
    ├── config.example.yaml        # public template without private paths
    ├── config.yaml                # local, ignored, mode 600
    ├── setup.sh
    ├── start.sh
    ├── stop.sh
    ├── emulator_run.py            # strict YAML reader and direct runner
    ├── preflight.sh               # shared command dependency checks
    ├── patches/                   # pinned app-only patch and license note
    ├── tests/                     # focused public lifecycle tests
    └── emulator-tmp/              # ignored portable build/image/runtime root, mode 700
        ├── BekenEmulator/         # generated checkout and build
        └── runtime/               # active disposable runtime, mode 700
            ├── process.json       # PID and process start identity
            ├── emulator.log
            └── scratch/
```

`scripts/.gitignore` excludes local YAML and legacy JSON configs, their temporary files, and all of `emulator/emulator-tmp/`. Legacy JSON is ignored for privacy but is not read by the runner. Private paths, images, logs, generated binaries, and runtime state are not intended for a commit.

Start validates the exact source named by `app_image` and binds that file directly read-only; it does not copy, rename, search for, or assume an image. A clean stop removes only `runtime/`, preserving the build and every source image. After a crash or refused cleanup, the runtime can remain for diagnosis; do not delete it while any recorded process is alive.

## Configuration

Let setup create the file, or provision it manually with private permissions:

```bash
install -m 600 scripts/emulator/config.example.yaml scripts/emulator/config.yaml
# Edit config.yaml, then retain mode 600.
```

```yaml
app_image: null
emulator_path: emulator-tmp/BekenEmulator/bekensim
emulator_args: ["--app-only", "-chip", "BK7231N", "-key", "TUYA", "{app_image}"]
emulator_env:
  EMU_MAX_INSNS: "0"
  PATH: /usr/bin:/bin
  HOME: "{scratch}"
  TMPDIR: "{scratch}"
  LANG: C
expect_sha256: null
wall_seconds: 300
ready_seconds: 15
```

The reader intentionally accepts only this small format: the seven documented top-level keys, scalar values, the inline JSON-style argument list, and a two-space-indented `emulator_env` map. Full-line comments, plain scalars, and single- or double-quoted strings are accepted. Unknown keys, duplicate keys, and deeper nesting are rejected; only full-line comments are supported. This is not a general YAML implementation.

| Key | Meaning |
| --- | --- |
| `app_image` | Required for start: one app container owned by the user with mode `600` and exactly `0x118F70` bytes. Relative paths resolve from `scripts/emulator/`. Start uses this exact file directly read-only and never copies it. |
| `emulator_path` | Written by `setup.sh`. Relative paths resolve from `scripts/emulator/`, keeping the script directory and `emulator-tmp/` portable. |
| `emulator_args` | Direct argument vector with exactly one standalone `{app_image}` entry. `{scratch}` and `{runtime}` are also resolved. Add `--realtime` here for realtime pacing. |
| `emulator_env` | String-valued environment map. Missing values are filled from `config.example.yaml`. `EMU_MAX_INSNS` must be a non-negative integer string; `"0"` disables the upstream instruction cap. |
| `expect_sha256` | Optional identity pin: `null` or 64 hexadecimal characters. |
| `wall_seconds` | Positive outer wall-clock limit; default `300`. GNU `timeout` enforces it without a supervisor process. |
| `ready_seconds` | Positive loader-validation wait limit; default `15`. |

A 2 MiB full backup is not a valid `app_image`; use the complete encoded app container. Private files must use exact mode `600`. Start rejects insecure permissions, symlinks, and files owned by another user. Setup repairs an existing regular config to mode `600` before updating it.

## Install or rebuild

```bash
scripts/emulator/setup.sh
# Edit scripts/emulator/config.yaml and set app_image before start.sh.
```

On a blank system, setup builds the emulator and provisions `config.yaml` with mode `600` and `app_image: null`. Start refuses that configuration until a valid image path is set. No image is copied, renamed, or discovered implicitly. The optional `setup.sh --app-image /path/to/image` validates and records the path without copying it; later setup runs preserve it when the option is omitted.

The fixed build target is `scripts/emulator/emulator-tmp/BekenEmulator`. Setup, start, and stop share an advisory `flock` lock on `emulator_run.py`. Setup refuses every existing runtime, including a stale one after natural emulator exit; run `stop.sh` first.

Setup performs these steps:

1. Create the portable `emulator-tmp/` root with mode `700` if absent.
2. For an absent checkout, create a unique owned staging directory, clone the pinned upstream there, check out commit `8b462686bb638d8a378c8f2f32b746cea8af7787`, and apply `patches/bk7231n-app-only.patch`.
3. Build the `cli` and `tests` targets and verify that `bekensim --help` exposes `--app-only`.
4. Move a successful new staging build to the fixed checkout. An existing patched checkout is rebuilt without editing, cleaning, resetting, or recursively deleting its source.
5. Create or update `config.yaml` with mode `600`, preserving an existing `app_image` unless `--app-image` replaces it, and fill missing values from the public template.

A failure before publication removes only that invocation's unique staging directory. If registration fails after publication, the generated checkout remains for diagnosis or retry. `--jobs N` changes parallelism and `--force` passes `-B` to Make. The patch and its tests remain under GNU GPL v3; the repository's MIT license does not replace that license.

## Start and stop

```bash
scripts/emulator/start.sh
scripts/emulator/stop.sh
```

Both commands reject arguments. Start validates the config, image, emulator, permissions, container size, limits, argument vector, environment, and optional SHA-256 pin before creating the runtime. It then resolves the placeholders and starts one detached process group directly through GNU `timeout` and Bubblewrap. There is no `_supervise` command and no supervisor process.

The runtime contains only `process.json`, `emulator.log`, and `scratch/`. The process record holds the PID and start identity. Start returns success only after both loader-validation markers are present and the recorded process is alive. GNU `timeout` enforces `wall_seconds` with an INT signal and a bounded KILL escalation.

The sandbox uses a read-only host filesystem bind, an explicitly read-only bind of the configured source, and a writable bind only for `scratch/`. Fresh `/proc` and `/dev`, separate network and PID namespaces, and dropped capabilities are used. `HOME` and `TMPDIR` normally point into `scratch/`. This is a diagnostic sandbox, not a claim of a complete security boundary for every possible host binary.

Stop is argument-free and idempotent. It validates the recorded process identity, signals with `SIGINT`, escalates to `SIGTERM` and `SIGKILL` only when necessary, and waits for live process-group members to disappear. Missing or malformed records, changed identities, unknown runtime-root entries, invalid links or permissions, and surviving processes cause a refusal rather than a success message or recursive cleanup. Only known runtime files and the disposable scratch tree are removed.

### Limits and identity

All public settings come from `config.yaml`. Set `EMU_MAX_INSNS` in `emulator_env` and add `--realtime` to `emulator_args` when needed. Without a SHA-256 pin, start emits an unpinned warning; this is not proof of approved image identity. A pin mismatch is rejected. These external checks are separate from the loader's mandatory internal format, CRC, and RBL checks.

## Tests and evidence limits

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/emulator/tests/test_lifecycle.py -v
make -C scripts/emulator/emulator-tmp/BekenEmulator check
```

The nine focused lifecycle tests use temporary script copies, fake emulators, real Bubblewrap sandboxes, GNU `timeout`, and public synthetic inputs. They cover strict YAML round-trips, direct start and idempotent stop, invalid input, wall limits, startup cleanup, unknown runtime files, YAML setup provisioning, active-run setup refusal, missing commands, and concurrent start/stop. They run without PyYAML and are synthetic lifecycle results, not real-app-image acceptance.

`make check` builds and runs the upstream `unittests` binary. Upstream module tests can skip external fixture suites. In particular, the separate app-only synthetic fixture suite requires public fixtures through `BK7231N_APP_FIXTURE_DIR`; those fixtures are not embedded here, and `SKIP app_only` with zero checks is not a pass. Real app-image evidence and its limits are recorded in [Emulator-assisted firmware diagnosis](emulator.md).

To remove the generated build, local images, and runtime together, stop first and then remove only `scripts/emulator/emulator-tmp/` and, if desired, the local `scripts/emulator/config.yaml` and its temporary file. Setup recreates them. Do not remove the portable root while an emulator is running.

See [Emulator-assisted firmware diagnosis](emulator.md) and the [emulator roadmap](emulator-roadmap.md) for evidence boundaries and the remaining API/GPIO acceptance order.
