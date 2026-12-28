# Reproducible BK7231N emulator setup and lifecycle

This guide builds the pinned BekenEmulator baseline with the strict BK7231N app-only loader and controls a bounded emulator through a local JSON configuration and argument-free start/stop scripts.

**Scope:** these scripts establish loader acceptance, process startup, limits, sandboxing, and cleanup. They do not establish an ESPHome API exchange, device info, entities, state updates, fog/laser/motor control, button behavior, bootloader/OTA behavior, radio performance, or physical hardware acceptance. `publish` and a real-client `status` remain separate roadmap steps; a live PID is not lamp functionality.

## Prerequisites

- Linux with a POSIX-compatible `/bin/sh`, Python 3, and the adjacent `preflight.sh` and `emulator_lamp.py` files
- Network access only when explicitly running `setup.sh` with an absent checkout so it can clone the pinned upstream repository
- For registration and start, an approved BK7231N app container outside this repository, owned by the user with mode `600`

| Invocation | Additional external requirements |
| --- | --- |
| `setup.sh` with an existing checkout | `flock`, GNU Make, a C++ compiler supported by the upstream Makefile, `grep`, `mkdir`, `chmod`, and `uname` |
| `setup.sh` with a new checkout | The existing-checkout tools plus `git`, `mktemp`, `mv`, and `rm` |
| `start.sh` | Bubblewrap at `/usr/bin/bwrap` |
| `stop.sh` | None beyond Python 3 and the shell |

The compiler defaults to `g++`. If `CXX` is set, its first word is checked as the compiler executable. Setup reports all missing commands for the selected build path before locking or changing files. Start and stop check Python before entering the helper; start's helper separately validates Bubblewrap, the input, and the emulator. No entry point installs missing packages. The `/bin/sh` interpreter itself must already exist.

## Files and local state

```text
scripts/
├── .gitignore                     # ignores local config and emulator-tmp/
└── emulator/
    ├── config.example.json        # public template without private paths
    ├── config.json                # local, ignored, mode 600
    ├── setup.sh
    ├── start.sh
    ├── stop.sh
    ├── emulator_lamp.py
    ├── preflight.sh               # shared command dependency checks
    ├── patches/                   # pinned app-only patch and license note
    ├── tests/                     # public lifecycle tests
    └── emulator-tmp/              # generated checkout/build only, ignored, mode 700
```

`scripts/.gitignore` excludes `emulator/config.json`, its atomic temporary file, and `emulator/emulator-tmp/`. Neither local paths nor generated binaries are intended for a commit.

The runtime is separate from the build tree. It uses a per-checkout directory below `~/.local/state/blisslight-evolve-esphome/`, outside the repository, with mode `700`. The original private app image stays outside the repository. Start copies it to `input.rbl` with mode `600` in that external runtime; `emulator.log` and the control state are external as well. A clean stop removes the runtime. After a crash or refused cleanup, the external runtime can remain for diagnosis; do not delete it while any recorded process is alive.

## Configuration

Let setup create the file, or provision it manually with private permissions:

```bash
install -m 600 scripts/emulator/config.example.json scripts/emulator/config.json
# Edit config.json, then retain mode 600.
```

```json
{
  "app_image": "/absolute/external/path/to/app-container.rbl",
  "emulator_path": "emulator-tmp/BekenEmulator/bekensim",
  "expect_sha256": null
}
```

| Key | Meaning |
| --- | --- |
| `app_image` | Required app container. Use an absolute path outside the repository; the file must be owned by the user, use private permissions (set exact mode `600`), and be exactly `0x118F70` bytes. Relative paths are resolved from `scripts/emulator/`. |
| `emulator_path` | Written by `setup.sh`. Relative paths are resolved from `scripts/emulator/`, so the script directory and `emulator-tmp/` can be moved together while stopped. |
| `expect_sha256` | Optional external identity pin: `null` or 64 hexadecimal characters. A CLI `--expect-sha256` overrides this value for one start. |

A 2 MiB full backup is not a valid `app_image` for this start path; use the complete encoded app container described above.

Private files must use exact mode `600`. For `app_image` and `config.json`, start validates user ownership and rejects every group/other permission bit, but does not enforce the exact owner bits; set mode `600` explicitly rather than relying on that minimum check. The configuration file must also be a non-symlink regular file. Start rejects insecure permissions with a `chmod 600` hint. Setup repairs an existing regular config to mode `600` before updating it, but rejects symlinks and files owned by another user.

## Install or rebuild

```bash
scripts/emulator/setup.sh --app-image /absolute/external/path/to/app-container.rbl
```

For later identical rebuilds, the image option can be omitted because the existing config is preserved:

```bash
scripts/emulator/setup.sh
```

The fixed build target is `scripts/emulator/emulator-tmp/BekenEmulator`; no target path argument or environment export is used. Setup, start, and stop take the same advisory `flock` lock on `emulator_lamp.py`, so cooperating invocations cannot overlap. While holding that lock, setup also refuses whenever the per-checkout runtime exists, including a stale runtime after a natural emulator exit. Run `stop.sh` first; this prevents a rebuild or config change underneath an active diagnostic run.

All three entry points source `preflight.sh`. Setup selects the command set before taking the lock; start and stop check Python before entering the helper. Missing commands are listed together with exit status 1. `setup.sh --help` remains available without the external toolchain.

Setup performs these steps:

1. Create `emulator-tmp/` with mode `700` if absent.
2. For an absent checkout, create a unique owned staging directory, clone the pinned upstream there, check out commit `8b462686bb638d8a378c8f2f32b746cea8af7787`, and apply `patches/bk7231n-app-only.patch`.
3. Build the `cli` and `tests` targets and verify that `bekensim --help` exposes `--app-only`.
4. Move a successful new staging build to the fixed checkout. An existing patched checkout is rebuilt without editing, cleaning, resetting, or recursively deleting its source.
5. Create or update `config.json` with mode `600`, preserving an existing `app_image` unless `--app-image` replaces it.

A failure before publication removes only that invocation's unique staging directory. If local config registration fails after publication, the generated fixed checkout remains for diagnosis or retry; setup never recursively rolls back a pre-existing tree. `--jobs N` changes parallelism and `--force` passes `-B` to Make.

The patch and its tests are derivative of BekenEmulator and remain under GNU GPL v3; the repository's MIT license does not replace that license.

## Start and stop

```bash
scripts/emulator/start.sh
scripts/emulator/stop.sh
```

No path arguments or exports are required. Start reads `config.json` and performs these steps:

1. Validate the configured input and emulator, file ownership, permissions, container size, and the optional SHA-256 pin.
2. Under the shared lifecycle lock, create the single external per-checkout runtime only if it does not exist. Duplicate or concurrent starts cannot reuse or clean up another start's runtime.
3. Copy the input to external `runtime/input.rbl` with mode `600` and hash the copy. The emulator executes this verified copy, so a later change to the original path cannot alter the evidenced bytes.
4. Start a detached supervisor and emulator process group with instruction and wall-clock limits.
5. Return success only after both loader-validation markers are present and both processes remain alive.

The sandbox uses a read-only host filesystem bind, an explicitly read-only input bind, and a writable bind only for the runtime's `scratch/` subdirectory. `launch.json`, `state.json`, `supervisor.json`, and `input.rbl` are therefore not emulator-writable through their paths. Fresh `/proc` and `/dev`, separate network and PID namespaces, dropped capabilities, and a minimal environment are used. `HOME` and `TMPDIR` point into `scratch/`; emulator output is intentionally connected to the external log descriptor. This is a diagnostic sandbox, not a claim of a complete security boundary for every possible host binary.

Stop is argument-free and idempotent. It requires valid supervisor and child identity records, signals with `SIGINT`, escalates to `SIGTERM` and `SIGKILL` only when necessary, and waits for live process-group members to disappear. Zombie-only groups are treated as stopped. Missing, empty, or malformed records; changed process identities; unknown runtime-root entries; invalid runtime links or permissions; and surviving processes cause a refusal rather than a success message or recursive cleanup. Only after processes stop does cleanup remove the disposable scratch tree and known runtime files. Supervisor escalation preserves the original limit, records `kill_sent`, and publishes an exit code only when observed; if its bounded post-SIGKILL wait expires, `exit_code` remains `null`.

Incomplete startup state is intentionally fail-safe but can require manual recovery. Preserve the external state and log for diagnosis and verify with system process tools that no recorded supervisor or emulator process remains. Only then remove that specific per-checkout runtime manually; do not recursively delete the whole state root or unknown files. Setup also refuses while the runtime exists.

### Optional start overrides

- `--expect-sha256 <64-hex>` overrides the configured pin for one start.
- `--max-insns N` and `--wall-seconds N` change the positive instruction and wall-clock limits.
- `--ready-seconds N` changes the loader-validation wait limit.
- `--realtime` enables realtime pacing.

Without a pin, start emits a warning and records `input_sha256_pinned: false`. The calculated hash is retained only in the external private runtime for traceability, not as proof of an approved identity. With a pin, a mismatch is rejected. These external checks are separate from the loader's mandatory internal format, CRC, and RBL checks.

## Tests and evidence limits

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/emulator/tests/test_lifecycle.py -v
make -C scripts/emulator/emulator-tmp/BekenEmulator check
```

Here, `make check` builds `unittests` when needed and executes it. In contrast, `make -j2 cli tests` in the public-baseline guide builds the CLI and test binaries; the subsequent `./unittests` runs only the unit-test binary.

The 23 lifecycle tests use temporary script copies, fake emulators, real Bubblewrap sandboxes, and public synthetic inputs. They cover literal argument-free start, local config provisioning and permission repair, idempotent setup, setup refusal during an active run, pinned and unpinned starts, wrong-hash rejection, duplicate and concurrent lifecycle calls, concurrent setup and failed-clone rollback, read-only control/input tamper attempts, fail-closed missing or empty records, unknown files, dangling links, wall limits, observed SIGKILL escalation, and post-spawn cleanup. Preflight cases also cover missing-command diagnostics without filesystem or config changes, setup help without external tools, existing rebuilds without clone tools, and stop with only Python in `PATH`.

The supervisor escalation test uses a direct-exec fake launcher so the fake emulator can ignore SIGINT/SIGTERM; the other lifecycle tests use real Bubblewrap. Upstream module tests can skip external fixture suites. In particular, the separate app-only synthetic fixture suite requires public fixtures through `BK7231N_APP_FIXTURE_DIR`; those fixtures are not embedded here, and `SKIP app_only` with zero checks is not a pass. Real app-image smoke and instruction-limit diagnostics are separate evidence steps recorded in [Emulator-assisted firmware diagnosis](emulator.md), not replacements for lamp-function acceptance.

To remove the generated build, stop first and then remove only `scripts/emulator/emulator-tmp/` and, if desired, the local `scripts/emulator/config.json` and its temporary file. Setup recreates them. Do not remove the build tree or external runtime while an emulator is running.

See [Emulator-assisted firmware diagnosis](emulator.md) and the [emulator roadmap](emulator-roadmap.md) for evidence boundaries and the remaining API/GPIO acceptance order.
