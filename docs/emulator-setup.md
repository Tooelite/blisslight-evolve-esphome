# Reproducible BK7231N emulator setup and lifecycle

This guide builds the pinned BekenEmulator baseline with the strict BK7231N app-only loader and controls a bounded emulator through a local YAML configuration and argument-free start/stop scripts.

**Scope:** these scripts establish loader acceptance, process startup, limits, sandboxing, and cleanup. They do not establish an ESPHome API exchange, device info, entities, state updates, fog/laser/motor control, button behavior, bootloader/OTA behavior, radio performance, or physical hardware acceptance. `publish` and a real-client `status` remain separate roadmap steps; a live PID is not lamp functionality.

## Prerequisites

- Linux with a POSIX-compatible `/bin/sh`, Python 3, and the adjacent `preflight.sh`, `emulator_lamp.py`, and `config.example.yaml` files
- PyYAML for `start.sh` and `setup.sh`, provided by `python3-yaml` or an existing Python environment with the `yaml` module; `stop.sh` does not require it
- Network access only when explicitly running `setup.sh` with an absent checkout so it can clone the pinned upstream repository
- For start, a mandatory `config.yaml` whose `app_image` names an approved BK7231N app container owned by the user with mode `600`; a repo-internal image must stay inside the ignored `emulator-tmp/` directory

| Invocation | Additional external requirements |
| --- | --- |
| `setup.sh` with an existing checkout | `flock`, GNU Make, a C++ compiler supported by the upstream Makefile, `grep`, `mkdir`, `chmod`, and `uname` |
| `setup.sh` with a new checkout | The existing-checkout tools plus `git`, `mktemp`, `mv`, and `rm` |
| `start.sh` | Bubblewrap at `/usr/bin/bwrap` |
| `stop.sh` | None beyond Python 3 and the shell |

The compiler defaults to `g++`. If `CXX` is set, its first word is checked as the compiler executable. Setup reports all missing commands for the selected build path before locking or changing files. Start and stop check Python before entering the helper; start and setup also check the `yaml` module before runtime or config changes. Start's helper separately validates Bubblewrap, the input, and the emulator. No entry point installs missing packages. The `/bin/sh` interpreter itself must already exist.

## Files and local state

```text
scripts/
├── .gitignore                     # ignores local config and emulator-tmp/
└── emulator/
    ├── config.example.yaml        # public template without private paths
    ├── config.yaml                # local, ignored, mode 600
    ├── setup.sh
    ├── start.sh
    ├── stop.sh
    ├── emulator_lamp.py
    ├── preflight.sh               # shared command dependency checks
    ├── patches/                   # pinned app-only patch and license note
    ├── tests/                     # public lifecycle tests
    └── emulator-tmp/              # ignored portable build/image/runtime root, mode 700
        ├── BekenEmulator/         # generated checkout and build
        └── runtime/               # active disposable runtime, mode 700
```

`scripts/.gitignore` excludes `emulator/config.yaml`, its atomic temporary file, the legacy `emulator/config.json` and its temporary file, and all of `emulator/emulator-tmp/`. Neither local paths, private images, logs, generated binaries, nor runtime state are intended for a commit.

The build and runtime share the ignored portable root `scripts/emulator/emulator-tmp/`. The runtime has the fixed path `emulator-tmp/runtime/` with mode `700`. Start validates the exact source named by `app_image` and binds that file directly read-only; it does not copy, rename, search for, or assume an image. `emulator.log` and the control state are inside the runtime. No runtime is created below `~/.local/state`. A clean stop removes only `runtime/`, preserving the build and any user-provided source image. After a crash or refused cleanup, the runtime can remain for diagnosis; do not delete it while any recorded process is alive.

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

Start requires `config.yaml` to exist and contain a valid `app_image`. There is no built-in image name, search path, or fallback image. A missing or unreadable config is an error before any runtime or process is created.

| Key | Meaning |
| --- | --- |
| `app_image` | Required for start: one app container owned by the user with private permissions (set exact mode `600`) and exactly `0x118F70` bytes. `null`, an empty value, an unresolved path, or an invalid file aborts before runtime creation. An external original is allowed. A repo-internal source is allowed only inside ignored `emulator-tmp/`, not inside its active `runtime/`; other repo-internal paths are rejected. Relative paths are resolved from `scripts/emulator/`. Start uses this exact file directly read-only and never copies it. |
| `emulator_path` | Written by `setup.sh`. Relative paths are resolved from `scripts/emulator/`, so the script directory and `emulator-tmp/` can be moved together while stopped. |
| `emulator_args` | Array of arguments passed to the configured emulator. It must contain exactly one standalone `{app_image}` argument. `{scratch}` and `{runtime}` are also resolved. The public template supplies the BK7231N app-only defaults; add `--realtime` here to enable realtime pacing. |
| `emulator_env` | Object of environment variable names and string values for the emulator. `{app_image}`, `{scratch}`, and `{runtime}` are resolved. Missing values are filled from `config.example.yaml`. `EMU_MAX_INSNS` must be a non-negative integer string; `"0"` disables the upstream instruction cap. |
| `expect_sha256` | Optional external identity pin: `null` or 64 hexadecimal characters. It is read only from this file. |
| `wall_seconds` | Positive wall-clock limit; default `300`. This outer bound remains active independently of the instruction limit. |
| `ready_seconds` | Positive loader-validation wait limit; default `15`. |

The older `max_insns` and `realtime` keys are accepted only when both `emulator_args` and `emulator_env` are absent. Setup migrates such a local config to the new keys and removes the old keys. Do not mix old and new keys in one file. The fixed sandbox envelope is owned by the lifecycle runner; the YAML controls the emulator binary, its arguments, and its environment rather than arbitrary shell syntax.

An existing `config.json` is read only while `config.yaml` is absent. Setup writes the YAML file, verifies it by reading it back, and only then removes the JSON file. If both files exist, start and registration refuse to choose between them.

A 2 MiB full backup is not a valid `app_image` for this start path; use the complete encoded app container described above.

Private files must use exact mode `600`. For `app_image` and `config.yaml`, start validates user ownership and rejects every group/other permission bit, but does not enforce the exact owner bits; set mode `600` explicitly rather than relying on that minimum check. The configuration file must also be a non-symlink regular file. Start rejects insecure permissions with a `chmod 600` hint. Setup repairs an existing regular config to mode `600` before updating it, but rejects symlinks and files owned by another user.

## Install or rebuild

```bash
scripts/emulator/setup.sh
# Edit scripts/emulator/config.yaml and set app_image before start.sh.
```

On a blank system, setup can build the emulator and provision `config.yaml` with mode `600` and `app_image: null`. It does not assume that any image exists. Start refuses that configuration until the user sets a valid image path. No image is copied, renamed, or discovered implicitly.

The optional `setup.sh --app-image /path/to/image` only validates the supplied file and records its path in `config.yaml`; it does not copy the image. Later setup runs preserve the configured image when the option is omitted.

The fixed build target is `scripts/emulator/emulator-tmp/BekenEmulator`; no target path argument or environment export is used. Setup, start, and stop take the same advisory `flock` lock on `emulator_lamp.py`, so cooperating invocations cannot overlap. While holding that lock, setup also refuses whenever the per-checkout runtime exists, including a stale runtime after a natural emulator exit. Run `stop.sh` first; this prevents a rebuild or config change underneath an active diagnostic run.

All three entry points source `preflight.sh`. Setup selects the command set before taking the lock; start and stop check Python before entering the helper. Missing commands are listed together with exit status 1. `setup.sh --help` remains available without the external toolchain.

Setup performs these steps:

1. Create the portable `emulator-tmp/` root with mode `700` if absent.
2. For an absent checkout, create a unique owned staging directory, clone the pinned upstream there, check out commit `8b462686bb638d8a378c8f2f32b746cea8af7787`, and apply `patches/bk7231n-app-only.patch`.
3. Build the `cli` and `tests` targets and verify that `bekensim --help` exposes `--app-only`.
4. Move a successful new staging build to the fixed checkout. An existing patched checkout is rebuilt without editing, cleaning, resetting, or recursively deleting its source.
5. Create or update `config.yaml` with mode `600`, preserving an existing `app_image` unless `--app-image` replaces it, fill missing lifecycle defaults, and write the config-driven emulator arguments and environment. Legacy instruction/realtime keys are migrated to the new representation.

A failure before publication removes only that invocation's unique staging directory. If local config registration fails after publication, the generated fixed checkout remains for diagnosis or retry; setup never recursively rolls back a pre-existing tree. `--jobs N` changes parallelism and `--force` passes `-B` to Make.

The patch and its tests are derivative of BekenEmulator and remain under GNU GPL v3; the repository's MIT license does not replace that license.

## Start and stop

```bash
scripts/emulator/start.sh
scripts/emulator/stop.sh
```

No path arguments, start overrides, or exports are required. Start and stop reject every argument; all public settings come from `config.yaml`. Start performs these steps:

1. Require `config.yaml` and validate its exact `app_image`, the emulator, file ownership, permissions, container size, lifecycle values, emulator arguments/environment, and the optional SHA-256 pin. Missing or invalid values abort before runtime creation.
2. Under the shared lifecycle lock, create the single fixed `emulator-tmp/runtime/` only if it does not exist. Duplicate or concurrent starts cannot reuse or clean up another start's runtime.
3. Record the configured source path, size, and start-time SHA-256 in the runtime state and bind that exact source read-only. No image copy is created. The source must remain unchanged during the run; later host-side changes are not monitored.
4. Resolve the configured placeholders, record the resulting command and environment in the private launch state, and start a detached supervisor and emulator process group with the configured wall-clock limit. The supervisor executes that recorded command instead of rebuilding emulator options in Python.
5. Return success only after both loader-validation markers are present and both processes remain alive.

The sandbox uses a read-only host filesystem bind, an explicitly read-only bind of the configured source, and a writable bind only for the runtime's `scratch/` subdirectory. `launch.json`, `state.json`, `supervisor.json`, and the configured source are therefore not emulator-writable through their paths. Fresh `/proc` and `/dev`, separate network and PID namespaces, and dropped capabilities are used. The default environment comes from `config.example.yaml`; `HOME` and `TMPDIR` point into `scratch/` unless the local config explicitly changes them. Emulator output is intentionally connected to the runtime log descriptor inside ignored `emulator-tmp/`. This is a diagnostic sandbox, not a claim of a complete security boundary for every possible host binary.

Stop is argument-free and idempotent. It requires valid supervisor and child identity records, signals with `SIGINT`, escalates to `SIGTERM` and `SIGKILL` only when necessary, and waits for live process-group members to disappear. Zombie-only groups are treated as stopped. Missing, empty, or malformed records; changed process identities; unknown runtime-root entries; invalid runtime links or permissions; and surviving processes cause a refusal rather than a success message or recursive cleanup. Only after processes stop does cleanup remove the disposable scratch tree and known runtime files. Supervisor escalation preserves the original limit, records `kill_sent`, and publishes an exit code only when observed; if its bounded post-SIGKILL wait expires, `exit_code` remains `null`.

Incomplete startup state is intentionally fail-safe but can require manual recovery. Preserve the portable runtime state and log for diagnosis and verify with system process tools that no recorded supervisor or emulator process remains. Only then remove that specific `emulator-tmp/runtime/` manually; do not recursively delete the whole portable root or unknown files. Setup also refuses while the runtime exists.

### Configuration-only limits and identity

`start.sh` and `stop.sh` accept no arguments. The emulator arguments and environment, instruction limit, wall-clock limit, loader wait, realtime pacing, and optional SHA-256 pin are changed only in `config.yaml`. Invalid values are rejected before runtime creation. Set `EMU_MAX_INSNS` in `emulator_env` and add `--realtime` to `emulator_args` when needed.

Without a pin, start emits a warning and records `input_sha256_pinned: false`. The calculated start-time hash is retained only in the ignored portable runtime for traceability, not as proof of an approved identity or as an immutable copy. With a pin, a mismatch is rejected. These external checks are separate from the loader's mandatory internal format, CRC, and RBL checks.

## Tests and evidence limits

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/emulator/tests/test_lifecycle.py -v
make -C scripts/emulator/emulator-tmp/BekenEmulator check
```

Here, `make check` builds `unittests` when needed and executes it. In contrast, `make -j2 cli tests` in the public-baseline guide builds the CLI and test binaries; the subsequent `./unittests` runs only the unit-test binary.

The lifecycle tests use temporary script copies, fake emulators, real Bubblewrap sandboxes, and public synthetic inputs. They cover literal argument-free start, local config provisioning and permission repair, idempotent setup, setup refusal during an active run, pinned and unpinned starts, wrong-hash rejection, duplicate and concurrent lifecycle calls, concurrent setup and failed-clone rollback, read-only control/input tamper attempts, fail-closed missing or empty records, unknown files, dangling links, wall limits, observed SIGKILL escalation, and post-spawn cleanup. Minimal adaptations cover the portable runtime path, config-only lifecycle limits, config-driven argument/environment substitution, legacy config migration, and direct read-only source use without a runtime image copy. These are synthetic lifecycle results, not real-app-image acceptance. Preflight cases also cover missing-command diagnostics without filesystem or config changes, setup help without external tools, existing rebuilds without clone tools, and stop with only Python in `PATH`.

The supervisor escalation test uses a direct-exec fake launcher so the fake emulator can ignore SIGINT/SIGTERM; the other lifecycle tests use real Bubblewrap. Upstream module tests can skip external fixture suites. In particular, the separate app-only synthetic fixture suite requires public fixtures through `BK7231N_APP_FIXTURE_DIR`; those fixtures are not embedded here, and `SKIP app_only` with zero checks is not a pass. Real app-image smoke and instruction-limit diagnostics are separate evidence steps recorded in [Emulator-assisted firmware diagnosis](emulator.md), not replacements for lamp-function acceptance.

To remove the generated build, any user-provided local images, and runtime together, stop first and then remove only `scripts/emulator/emulator-tmp/` and, if desired, the local `scripts/emulator/config.yaml` and its temporary file. Setup recreates them. Do not remove the portable root while an emulator is running. A normal stop removes only `runtime/` and preserves the build and every source image.

See [Emulator-assisted firmware diagnosis](emulator.md) and the [emulator roadmap](emulator-roadmap.md) for evidence boundaries and the remaining API/GPIO acceptance order.
