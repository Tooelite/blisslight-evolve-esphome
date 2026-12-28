# Reproducible BK7231N emulator setup and lifecycle

This guide builds the pinned BekenEmulator baseline with the strict BK7231N app-only loader and controls a bounded, network-isolated process through `start.sh` and `stop.sh`.

**Scope:** these scripts establish input identity, loader acceptance, process startup, limits, isolation, and cleanup. They do not establish an ESPHome API exchange, device info, entities, state updates, fog/laser/motor control, button behavior, bootloader/OTA behavior, radio performance, or physical hardware acceptance. `publish` and a real-client `status` remain separate roadmap steps; a live PID is not lamp functionality.

## Prerequisites

- Linux with Python 3, Bubblewrap (`bwrap` at `/usr/bin/bwrap`), Git, GNU Make, and a C++ compiler supported by the upstream Makefile
- Network access only when explicitly running `setup.sh --new-dir` to clone the pinned upstream repository
- An approved BK7231N app container outside this repository, with mode `600`
- A private runtime location outside this repository; the runtime directory must have mode `700`

The setup pins BekenEmulator commit `8b462686bb638d8a378c8f2f32b746cea8af7787` and applies [the app-only patch](../scripts/emulator/patches/bk7231n-app-only.patch). The patch and its tests are derivative of BekenEmulator and remain under its GNU GPL v3 license; the repository's MIT license does not replace that license.

## Build from the pinned upstream

Choose a **new, absolute, external directory**. The command refuses to overwrite an existing path and refuses any directory inside this repository.

```bash
scripts/emulator/setup.sh --new-dir /absolute/external/BekenEmulator --jobs 2
```

The script performs these steps:

1. Clone the upstream repository without checking out a branch.
2. Check out the pinned commit in detached HEAD state.
3. Check and apply `scripts/emulator/patches/bk7231n-app-only.patch`.
4. Build the `cli` and `tests` targets.
5. Verify that `bekensim --help` exposes `--app-only`.
6. Register the binary in the private per-user configuration for automatic `start.sh` discovery.

To force a complete rebuild, append `--force`. No clean, reset, stash, or history-changing Git command is used.

### Build an existing patched tree

```bash
scripts/emulator/setup.sh --existing-dir /absolute/external/BekenEmulator --jobs 2
```

This mode only creates or updates build artifacts. It requires the app-only loader source to be present and never applies the patch, edits source files, cleans the tree, or changes Git history. It is intended for an explicitly approved existing working tree, including one with uncommitted loader work.

Both build modes register the emulator in `${XDG_CONFIG_HOME:-$HOME/.config}/blisslight-evolve-esphome/emulator.json`. The configuration directory has mode `700` and the file mode `600`. Only the emulator location is registered; no app image, image hash, credentials, or runtime path is stored there.

On a clean system, `setup.sh` creates a missing configuration directory and file automatically; no manual directory creation or file editing is required. Repeating setup is idempotent and updates the same registration. The lifecycle suite covers this fresh-system provisioning, repeated setup, and the subsequent start without an export.

## Input contract

`start.sh` accepts one complete encoded BK7231N LibreTiny app container of exactly `0x118F70` bytes. It is not a UF2 file, a renamed UF2, a partial dump, or a complete flash image.

The loader strictly validates the application frames, terminal RBL header, RBL CRCs/hash, decryption stream, and linked ARM vectors. Intermediate container padding is preserved but is not represented as validated application data. App-only execution does not test the bootloader or OTA path.

The caller must supply the approved SHA-256 identity with `--expect-sha256`. The script compares it before launch and records the identity only inside the private runtime. Input and runtime must be outside the repository; group/other permissions on the input are rejected.

## Start

Run `setup.sh` once to build and register the emulator. Afterwards, neither an environment export nor an `--emulator` option is needed; `start.sh` resolves the registered binary internally:

```bash
scripts/emulator/start.sh \
  --input "$APPROVED_APP_CONTAINER" \
  --runtime "$EMULATOR_RUNTIME" \
  --expect-sha256 "$APPROVED_APP_CONTAINER_SHA256" \
  --max-insns 200000000 \
  --wall-seconds 300
```

The app image remains an explicit runtime parameter and is never hardcoded into the scripts. `EMULATOR_RUNTIME` may be absent or an existing empty directory with mode `700`; its parent must exist. A non-empty runtime is rejected rather than cleaned automatically.

The start sequence:

1. Verify file type, ownership, permissions, container size, and SHA-256.
2. Create private `launch.json`, `state.json`, and `emulator.log` files with mode `600` in the runtime.
3. Start a detached supervisor and a separate emulator process group.
4. Run `bekensim --app-only -chip BK7231N -key TUYA` under `bwrap --unshare-net --die-with-parent`.
5. Set both `EMU_MAX_INSNS` and a wall-clock deadline.
6. Return success only after both loader-validation markers are present and the supervisor and emulator processes are still alive.

`TUYA` selects the emulator's public standard key name; it is not a private credential. No LAN publication, port forwarding, mDNS responder, `--net-out`, cloud access, or physical device access is enabled.

Optional settings:

- `--emulator` overrides the registered binary for one invocation; `BEKENEMULATOR_BIN` remains an optional environment override, not a required export.
- `--realtime` enables the emulator's realtime pacing.
- `EMULATOR_MAX_INSNS` and `EMULATOR_WALL_SECONDS` change the defaults when the corresponding options are omitted.
- `--ready-seconds` changes the loader-validation wait limit.

## Stop

```bash
scripts/emulator/stop.sh --runtime "$EMULATOR_RUNTIME"
```

Stop is idempotent. It verifies recorded Linux process identities, signals the supervisor and emulator process groups with `SIGINT`, escalates to `SIGTERM` and `SIGKILL` only if needed, and waits for both groups to disappear. It then removes only the known runtime files and the runtime directory.

If a process identity changed, processes remain alive, or unrecognised files appear in the runtime, stop fails and leaves the runtime in place for investigation. It never recursively deletes an unknown directory.

## Lifecycle tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/emulator/tests/test_lifecycle.py -v
```

The tests use a harmless fake emulator with real Bubblewrap isolation and temporary public inputs. They cover fresh-system configuration provisioning, idempotent repeated setup, private registration, start without an export or emulator option, missing-registration handling, start/readiness, duplicate-start rejection, wrong-hash rejection, input permissions, wall-time limits, process-group cleanup, runtime removal, and idempotent stop. They do not execute private firmware and are not a substitute for the loader's synthetic fixture suite or the roadmap's lamp-function acceptance.

See [Emulator-assisted firmware diagnosis](emulator.md) and the [emulator roadmap](emulator-roadmap.md) for evidence boundaries and the remaining API/GPIO acceptance order.
