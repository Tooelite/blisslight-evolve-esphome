# Set up the BK7231N emulator

This guide covers the **BlissLights Evolve SKY-EVOLVE-B-RCWB** with a **Tuya CBU / BK7231N** module. It builds the pinned BekenEmulator with the project app-only patch, configures a private application image and controls the emulator through argument-free scripts. Run the commands from the repository root.

[Prerequisites](#prerequisites) · [Installation](#install-the-emulator) · [Configuration](#configure-the-local-image) · [Start and stop](#start-and-stop-the-emulator) · [Tests](#run-the-tests)

> [!IMPORTANT]
> The scripts cover input validation, app-only loader startup, limits, sandboxing and cleanup. They do not provide `publish.sh` or a real-client `status.sh`, and a successful start is not an ESPHome API or lamp-function test.

## Prerequisites

The required input is one complete encoded BK7231N app container of exactly `0x118F70` bytes. It is not a UF2, a partial dump or a complete 2 MiB flash backup. The image can contain credentials and must stay private.

Setup cannot convert a UF2 into this container. Provide an already verified encoded app container. Do not rename a UF2 or pad a partial dump. A separately verified conversion is a diagnostic input step only, not exact UF2 execution or OTA approval. See the [pre-OTA gate](emulator-roadmap.md#pre-ota-emulator-gate).

- **System.** Linux with a POSIX-compatible `/bin/sh` and Python 3. Only the Python standard library is used; PyYAML is not required. Keep `preflight.sh`, `emulator_run.py` and `config.example.yaml` next to the scripts.
- **Setup tools.** `flock`, GNU Make, a C++ compiler supported by the upstream Makefile, `grep`, `mkdir`, `chmod` and `uname`. A new checkout also needs `git`, `mktemp`, `mv` and `rm`.
- **Start tools.** GNU `timeout` and Bubblewrap at `/usr/bin/bwrap`.
- **Stop tools.** Python 3 and the shell.
- **Private image.** A file owned by the current user with mode `600`. A repo-internal image must be inside the ignored `scripts/emulator/emulator-tmp/` directory.

`g++` is the default compiler. Set `CXX` to choose another compiler executable. No entry point installs packages. Network access is needed only when setup clones an absent upstream checkout.

## Install the emulator

Normal installation:

```bash
scripts/emulator/setup.sh
```

Validate and register an image in the same run:

```bash
scripts/emulator/setup.sh --app-image /absolute/path/to/app-container.rbl
```

Setup builds in the fixed portable directory `scripts/emulator/emulator-tmp/BekenEmulator`:

1. Clone commit `8b462686bb638d8a378c8f2f32b746cea8af7787` and apply `patches/bk7231n-app-only.patch`.
2. Build the `cli` and `tests` targets.
3. Confirm that `bekensim --help` exposes `--app-only`.
4. Publish the successful build to `emulator-tmp/BekenEmulator`.
5. Create or update `config.yaml` with mode `600`.

An existing checkout is rebuilt in place. Setup does not reset, clean or recursively delete its source. Stop a running emulator first with `scripts/emulator/stop.sh`; setup refuses an existing runtime, including a stale one.

| Option | Purpose |
| --- | --- |
| `--app-image PATH` | Validate and record the exact image path without copying it. Later setup runs keep the path when the option is omitted. |
| `--jobs N` | Set build parallelism to a positive integer. Default `2`; `JOBS` also provides the value. |
| `--force` | Pass `-B` to Make for a forced rebuild. |

A blank setup writes `app_image: null`. Set a valid image before start. Setup never copies, renames or searches for an image.

The patch and its tests remain under GNU GPL v3. The repository MIT license does not replace that license.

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
    └── runtime/          # disposable runtime, mode 700
```

`scripts/.gitignore` excludes the local YAML and legacy JSON configs, their temporary files and all of `emulator-tmp/`. Legacy JSON is ignored for privacy but not read. Private paths, images, logs, generated binaries and runtime state are not intended for a commit.

## Configure the local image

Setup creates `scripts/emulator/config.yaml`. To create the file manually:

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
# Optional network section; see below. Without it, start keeps --unshare-net.
# network:
#   mode: host
#   host_address: 127.0.0.1
#   port: 6053
#   wifi_role: auto
#   wifi_ssid: null
#   wifi_passphrase: null
#   mdns_enabled: false
#   mdns_instance: blisslight-evolve
```

| Key | Purpose |
| --- | --- |
| `app_image` | Required for start. The complete encoded app container, exactly `0x118F70` bytes. Relative paths resolve from `scripts/emulator/`. |
| `emulator_path` | Emulator executable, normally written by setup. Relative paths resolve from `scripts/emulator/`. |
| `emulator_args` | Direct argument vector with exactly one standalone `{app_image}` entry. `--realtime` enables realtime pacing. |
| `emulator_env` | String-valued environment entries. Missing entries come from the template. `EMU_MAX_INSNS` must be a non-negative integer string; `"0"` disables the instruction cap. |
| `expect_sha256` | Optional identity pin: `null` or 64 hexadecimal characters. `null` emits an unpinned warning; a mismatch aborts start. |
| `wall_seconds` | Positive outer wall-clock limit. Default `300`. |
| `ready_seconds` | Positive wait limit for loader validation. Default `15`. |

Available placeholders are `{app_image}`, `{scratch}` and `{runtime}`. Unknown placeholders are rejected.

Supported configuration format: seven required top-level keys, an inline JSON-style `emulator_args` list, a two-space-indented `emulator_env` map and an optional two-space-indented `network` map. Full-line comments are supported; inline comments are not. Unknown keys, duplicate keys and deeper nesting are rejected. This is not a general YAML implementation.

### Optional network section

Without a `network` section, start keeps the isolated `--unshare-net` network namespace and publishes nothing. With one, start shares the host network namespace, attaches the configured virtual Wi-Fi peer and publishes the lamp API through the emulator's own `--net-forward`:

| Key | Purpose |
| --- | --- |
| `network.mode` | `host` publishes on loopback; `lan` publishes on a non-loopback LAN address through an additional tracked proxy process. |
| `network.host_address` | Loopback address in host mode (default `127.0.0.1`); a non-loopback IPv4 LAN address in lan mode. |
| `network.port` | TCP port published as `LPORT:DPORT` on the host address, default `6053`. If the port is unavailable, start fails before launch. |
| `network.wifi_role` | `auto`, `sta` or `ap` for the virtual peer, default `auto`. |
| `network.wifi_ssid` | SSID of the virtual peer, `null` for no peer. |
| `network.wifi_passphrase` | WPA2 passphrase (8 to 63 characters); requires `wifi_ssid`. |
| `network.mdns_enabled` | `lan` only. Starts a tracked mDNS responder on UDP `5353` advertising `_esphomelib._tcp.local` with the LAN address and port, for Android "Find lamp". |
| `network.mdns_instance` | Single DNS label used as the advertised instance and hostname, default `blisslight-evolve`. |

Start succeeds only when the loader markers are present, the recorded processes are alive and the configured port accepts a connection. In `lan` mode the proxy and mDNS responder are recorded in `process.json` next to the emulator PID; `stop.sh` terminates all recorded process groups and removes the runtime.

> [!WARNING]
> `host` and `lan` modes share the host network namespace and each needs an explicitly approved path. `lan` publication, the proxy, firewall changes and any router access are separate approvals; see the [roadmap](emulator-roadmap.md). The Wi-Fi passphrase is passed on the emulator command line and is visible in the process list while the emulator runs; it is never written to logs or runtime files. The mDNS responder shares UDP `5353` with SO_REUSEADDR and answers multicast queries, like any other mDNS participant. `--net-out` remains out of scope.

### Baked-in Wi-Fi credentials of the image

The emulator models the BK7231N Wi-Fi MAC in software; the guest never uses the host's real WLAN. `--wifi-peer` runs a virtual access point with a user-mode IP stack (DHCP server included) inside the emulator, so the SSID and passphrase baked into the app image are consumed only in the WPA2 handshake against that virtual AP. Set `network.wifi_ssid` and `network.wifi_passphrase` to the same values baked into the image (from the private firmware YAML); they stay in the ignored, mode-`600` `config.yaml`. A mismatch fails association and appears as `[WIFI]` errors in `emulator.log`. The host network is used only for the publication sockets (`--net-forward` on loopback, the `lan` proxy on the LAN address); guest traffic cannot reach the real network because `--net-out` stays disabled.

Use mode `600` for private files and mode `700` for `emulator-tmp/` and its runtime. Start uses the configured image directly read-only; it does not copy, rename, search for or assume an image. A missing config or invalid `app_image` aborts before runtime creation. Valid and invalid inputs are defined in the [diagnosis guide](emulator.md#choose-the-correct-input).

## Start and stop the emulator

```bash
scripts/emulator/start.sh
scripts/emulator/stop.sh
```

Both commands reject arguments. All settings come from `config.yaml`; no path exports or command-line image parameters are used.

1. **Validate before launch.** Start checks the config, image, emulator, permissions, limits, argument vector, environment and optional SHA-256 pin before creating the runtime.
2. **Launch detached.** The runner resolves the placeholders and starts one detached process group through GNU `timeout` and Bubblewrap. No supervisor process is used.
3. **Check start acceptance.** Start succeeds only when both loader-validation markers are present and the recorded process is alive. This is loader and lifecycle evidence, not API or lamp-function acceptance.
4. **Bound the run.** `wall_seconds` is the outer wall-clock limit.
5. **Stop by recorded identity.** Stop uses the recorded PID and start identity, waits for the process group to exit and only then removes the known runtime files.

The active runtime contains only:

```text
scripts/emulator/emulator-tmp/runtime/
├── process.json   # PID and process start identity
├── emulator.log
└── scratch/
```

Bubblewrap uses read-only host and image binds, a writable `scratch/`, fresh `/proc` and `/dev`, separate network and PID namespaces, dropped capabilities and `--die-with-parent`. `HOME` and `TMPDIR` normally point into `scratch/`. This is a diagnostic sandbox, not a complete security boundary for every possible host binary.

### If stop refuses cleanup

Stop is idempotent and preserves the build and every source image. It refuses cleanup when runtime links or permissions are invalid, the process record is missing or malformed, the process identity changed, unknown runtime entries exist, or processes are still alive.

Do not recursively delete a remaining runtime. Check its process record, permissions, unknown entries and live processes first, then rerun `scripts/emulator/stop.sh`.

### Limits and image identity

Use a positive `EMU_MAX_INSNS` value only for a diagnostic instruction cap. `"0"` disables the instruction cap while `wall_seconds` remains active. Add `--realtime` to `emulator_args` when realtime pacing is required.

Without a SHA-256 pin, start emits an unpinned warning; this does not prove approved image identity. A pin mismatch is rejected. The optional external pin is separate from the loader's mandatory internal format, CRC and RBL checks.

## Run the tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/emulator/tests/test_lifecycle.py -v
make -C scripts/emulator/emulator-tmp/BekenEmulator check
```

The nine lifecycle tests use only the Python standard library, temporary script copies, fake emulators, real Bubblewrap sandboxes, GNU `timeout` and public synthetic inputs. They cover config and input, lifecycle, and cleanup. These are synthetic lifecycle results, not real-app-image acceptance.

`make check` builds and runs the upstream `unittests` binary. The app-only synthetic fixture suite requires public fixtures through `BK7231N_APP_FIXTURE_DIR`; those fixtures are not embedded in this repository, and `SKIP app_only` with zero checks is not a pass.

Real app-image evidence and its limits are recorded in [Emulator-assisted firmware diagnosis](emulator.md#verification-status).

## Remove the local installation

> [!WARNING]
> Stop the emulator first. The commands below delete the generated build, repo-local images, runtime and local configuration.

```bash
scripts/emulator/stop.sh
rm -rf -- scripts/emulator/emulator-tmp
rm -f -- scripts/emulator/config.yaml scripts/emulator/.config.yaml.tmp
rm -f -- scripts/emulator/config.json scripts/emulator/.config.json.tmp
```

External images are not removed. Setup recreates the deleted local state. Never remove `emulator-tmp/` while an emulator is running. The [roadmap](emulator-roadmap.md) lists the remaining API and GPIO acceptance work.
