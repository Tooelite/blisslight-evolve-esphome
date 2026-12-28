# Set up the BK7231N emulator

This guide applies to the **BlissLights Evolve SKY-EVOLVE-B-RCWB** with a **Tuya CBU / BK7231N** module. Build the pinned BekenEmulator with the project's app-only patch, configure a private application image, and control the emulator through argument-free scripts. Run the commands from the repository root.

[Prerequisites](#prerequisites) · [Installation](#install-the-emulator) · [Configuration](#configure-the-local-image) · [Start and stop](#start-and-stop-the-emulator) · [Tests](#run-the-tests)

> [!IMPORTANT]
> These scripts validate the input, start the app-only loader, enforce limits and clean up the process. They do not provide `publish.sh` or a real-client `status.sh`. A successful start is not an ESPHome API or lamp-function test.

## Prerequisites

The current input is one complete encoded BK7231N app container of exactly `0x118F70` bytes. It is not a UF2, a partial dump or a complete 2 MiB flash backup. The image can contain credentials and must remain private.

Setup does not include a command to convert a UF2 into this container. Provide an already verified encoded app container; do not rename a UF2 or pad a partial dump. A separately verified conversion is only a diagnostic input step, not exact UF2 execution or OTA approval. See the [pre-OTA gate](emulator-roadmap.md#pre-ota-emulator-gate) for that boundary.

- **System.** Linux with a POSIX-compatible `/bin/sh` and Python 3. Only the Python standard library is used; PyYAML is not required.
- **Setup tools.** `flock`, `make`, `g++` or `CXX`, `grep`, `mkdir`, `chmod` and `uname`. A new checkout also needs `git`, `mktemp`, `mv` and `rm`.
- **Start tools.** GNU `timeout` and Bubblewrap at `/usr/bin/bwrap`.
- **Stop tools.** Python 3 and the shell.
- **Private image.** A file owned by the current user with mode `600`. A repo-internal image must be inside the ignored `scripts/emulator/emulator-tmp/` directory.

The compiler defaults to `g++`. If `CXX` is set, setup checks its first word as the executable. Setup reports missing commands before locking or changing files. Start checks Python and `timeout`; the runner separately validates Bubblewrap, the image and the emulator.

No entry point installs packages. Network access is needed only when setup has to clone an absent upstream checkout.

## Install the emulator

Start with the normal installation:

```bash
scripts/emulator/setup.sh
```

To validate and register an image in the same run:

```bash
scripts/emulator/setup.sh --app-image /absolute/path/to/app-container.rbl
```

Setup uses a fixed, portable build directory and performs the following steps:

1. **Create the portable root.** Create `scripts/emulator/emulator-tmp/` with mode `700` if it is absent.
2. **Prepare the source.** For a new installation, clone commit `8b462686bb638d8a378c8f2f32b746cea8af7787` into a unique owned staging directory and apply `patches/bk7231n-app-only.patch`.
3. **Build and inspect.** Build the `cli` and `tests` targets. Confirm that `bekensim --help` exposes `--app-only`.
4. **Publish the build.** Move a successful new staging build to `scripts/emulator/emulator-tmp/BekenEmulator`. Rebuild an existing checkout without editing, resetting, cleaning or recursively deleting its source.
5. **Register the local config.** Create or update `config.yaml` with mode `600`. Preserve `app_image` unless `--app-image` replaces it, and fill missing values from the public template.

| Option | Purpose |
| --- | --- |
| `--app-image PATH` | Validate and record the exact image path without copying it. Later setup runs preserve the path when this option is omitted. |
| `--jobs N` | Set build parallelism to a positive integer. The default is `2`; the `JOBS` environment variable can also provide the value. |
| `--force` | Pass `-B` to Make for a forced rebuild. |

**Existing checkout validation.** An existing `emulator-tmp/BekenEmulator` path must be a real directory containing `src/beken/beken_app_only.cpp`. Symlinks, non-directories and trees without this loader are refused before rebuilding.

**Existing runtimes and locking.** Setup, start and stop share an advisory `flock` lock on `emulator_run.py`, so these operations cannot overlap. Setup refuses every existing runtime, including a stale one. Run `scripts/emulator/stop.sh` before setup in that case.

**Failure handling.** A failure before publication removes only that invocation's staging directory. If config registration fails after publication, the generated checkout remains available for diagnosis or retry.

**First start.** A blank setup writes `app_image: null`. Start refuses this config until you set a valid image. Setup never copies, renames or searches for an image.

The patch and its tests remain under GNU GPL v3. The repository's MIT license does not replace that license.

## Local files and privacy

```text
scripts/emulator/
├── config.example.yaml   # public template
├── config.yaml           # local, ignored, mode 600
├── setup.sh
├── start.sh
├── stop.sh
├── emulator_run.py
├── preflight.sh
├── patches/
├── tests/
└── emulator-tmp/         # ignored, mode 700
    ├── BekenEmulator/    # generated checkout and build
    └── runtime/          # active disposable runtime, mode 700
```

`scripts/.gitignore` excludes local YAML and legacy JSON configs, their temporary files and the complete `emulator-tmp/` tree. Legacy JSON is ignored for privacy but is not read. Private paths, images, logs, generated binaries and runtime state are not intended for a commit.

## Configure the local image

Setup creates `scripts/emulator/config.yaml`. To create a new local file manually instead, use:

```bash
install -m 600 scripts/emulator/config.example.yaml scripts/emulator/config.yaml
```

Edit only the ignored local file and set `app_image` to the exact private app container:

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

| Key | Purpose |
| --- | --- |
| `app_image` | Required for start. Selects the complete encoded app container of exactly `0x118F70` bytes. |
| `emulator_path` | Selects the emulator executable, normally written by setup. |
| `emulator_args` | Defines the direct argument vector. Exactly one standalone `{app_image}` entry is required. `{scratch}` and `{runtime}` are also resolved; `--realtime` enables realtime pacing. |
| `emulator_env` | Defines string-valued environment entries. Missing entries are filled from the template. `EMU_MAX_INSNS` must be a non-negative integer string; `"0"` disables the instruction cap. |
| `expect_sha256` | Optionally pins the image identity to 64 hexadecimal characters. `null` emits an unpinned warning; a mismatch aborts start. |
| `wall_seconds` | Sets the positive outer wall-clock limit. The default is `300`. |
| `ready_seconds` | Sets the positive wait limit for loader validation. The default is `15`. |

Relative paths for `app_image` and `emulator_path` resolve from `scripts/emulator/`. Placeholders are resolved in both `emulator_args` and `emulator_env`. Only `{app_image}`, `{scratch}` and `{runtime}` are available; unknown placeholders are rejected.

The reader intentionally accepts only the documented structure: seven top-level keys, an inline JSON-style argument list and a two-space-indented `emulator_env` map. Plain, single-quoted and double-quoted scalars are supported. This is not a general YAML implementation.

Full-line comments are supported, but inline comments are not. Unknown keys, duplicate keys and deeper nesting are rejected so that a misspelled or unsupported setting cannot pass unnoticed.

Start binds the configured image directly read-only. It does not copy, rename, search for or assume an image. A missing config or invalid `app_image` aborts before runtime creation.

Provision private files with mode `600`. The input preflight rejects symlinks in `config.yaml` and `app_image`, group/other access and files owned by another user. The image target must be a regular file; after path resolution, a target inside the repository must stay inside ignored `emulator-tmp/` and outside the runtime directory.

The portable and runtime directories must be real directories owned by the user with mode `700`, not symlinks. Setup repairs an existing regular config to mode `600` before updating it.

## Start and stop the emulator

```bash
scripts/emulator/start.sh
scripts/emulator/stop.sh
```

Both commands reject arguments. All settings come from `config.yaml`; no path exports or command-line image parameters are used.

1. **Validate before launch.** Start checks the config, exact container size, image, emulator, permissions, limits, argument vector, environment and optional SHA-256 pin before creating the runtime.
2. **Launch directly.** The runner resolves the placeholders and starts one detached process group through GNU `timeout` and Bubblewrap. There is no supervisor and there are no separate launch or state files.
3. **Check start acceptance.** Start returns success only after both loader-validation markers are present and the recorded process is alive.
4. **Enforce the wall limit.** GNU `timeout` sends INT at `wall_seconds` and escalates to KILL after 5 seconds if needed.
5. **Stop by process identity.** Stop validates the recorded PID and start identity. It signals SIGINT and escalates through SIGTERM and SIGKILL only when the earlier grace periods expire. It waits until no live process-group members remain.

The active runtime contains only these disposable files:

```text
scripts/emulator/emulator-tmp/runtime/
├── process.json   # PID and process start identity
├── emulator.log
└── scratch/
```

Bubblewrap uses read-only host and image binds, a writable `scratch/`, fresh `/proc` and `/dev`, separate network and PID namespaces, dropped capabilities and `--die-with-parent`. `HOME` and `TMPDIR` normally point into `scratch/`. This is a diagnostic sandbox, not a complete security boundary for every possible host binary.

### If stop refuses cleanup

Stop is idempotent and preserves the build and every source image. Invalid runtime links or permissions, missing or malformed records, and changed process identities are refused before signaling.

Unknown runtime entries prevent cleanup after process termination. Surviving processes prevent a success result. Only known runtime files and the disposable scratch tree are removed. Do not recursively delete a remaining runtime; diagnose its records, processes and unknown entries first.

### Limits and image identity

Use a positive `EMU_MAX_INSNS` value only for diagnostic instruction caps. `"0"` disables the instruction cap while `wall_seconds` remains active. Add `--realtime` to `emulator_args` when realtime pacing is required.

Without a SHA-256 pin, start emits an unpinned warning; this does not prove approved image identity. A pin mismatch is rejected. This external check is separate from the loader's mandatory internal format, CRC and RBL checks.

## Run the tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/emulator/tests/test_lifecycle.py -v
make -C scripts/emulator/emulator-tmp/BekenEmulator check
```

The nine lifecycle tests use only the Python standard library, temporary script copies, fake emulators, real Bubblewrap sandboxes, GNU `timeout` and public synthetic inputs. Their coverage is grouped by purpose:

- **Config and input:** strict YAML round-trips, invalid input including image symlinks, setup provisioning, active-run setup refusal and missing commands.
- **Lifecycle:** direct start, idempotent stop, wall limits and concurrent start/stop.
- **Cleanup:** startup failure cleanup and unknown runtime files.

These are synthetic lifecycle results, not real-app-image acceptance.

`make check` builds and runs the upstream `unittests` binary. Upstream module tests can skip external fixture suites. The app-only synthetic fixture suite requires public fixtures through `BK7231N_APP_FIXTURE_DIR`; `SKIP app_only` with zero checks is not a pass.

Real app-image evidence and its limits are recorded in [Emulator-assisted firmware diagnosis](emulator.md#verification-status).

## Remove the local installation

> [!WARNING]
> Stop the emulator first. The following commands delete the generated build, repo-local images, runtime and local configuration.

```bash
scripts/emulator/stop.sh
rm -rf -- scripts/emulator/emulator-tmp
rm -f -- scripts/emulator/config.yaml scripts/emulator/.config.yaml.tmp
rm -f -- scripts/emulator/config.json scripts/emulator/.config.json.tmp
```

External images are not removed. Setup recreates the deleted local state. Never remove `emulator-tmp/` while an emulator is running. The [roadmap](emulator-roadmap.md) lists the remaining API and GPIO acceptance work.
