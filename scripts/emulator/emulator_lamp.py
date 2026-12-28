#!/usr/bin/env python3
"""Config-driven, bounded BK7231N emulator lifecycle.

This implements only start/stop. It does not establish ESPHome API, GPIO/PWM,
bootloader, OTA, radio, or physical hardware acceptance.
"""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import time

CONTAINER_SIZE = 0x118F70
SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent
REPO_ROOT = SCRIPT_DIR.parent.parent
CONFIG_PATH = SCRIPT_DIR / "config.yaml"
LEGACY_CONFIG_PATH = SCRIPT_DIR / "config.json"
CONFIG_TEMPLATE_PATH = SCRIPT_DIR / "config.example.yaml"
CONFIG_KEY_ORDER = (
    "app_image", "emulator_path", "emulator_args", "emulator_env",
    "expect_sha256", "wall_seconds", "ready_seconds",
)
PORTABLE_ROOT = SCRIPT_DIR / "emulator-tmp"
DEFAULT_RUNTIME = PORTABLE_ROOT / "runtime"
# Legacy keys are accepted for existing local configs and migrated by setup.
CONFIG_DEFAULTS = {
    "expect_sha256": None,
    "max_insns": 0,
    "wall_seconds": 300,
    "ready_seconds": 15,
    "realtime": False,
}
PLACEHOLDER_PATTERN = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")
READY_MARKERS = (
    "BK7231N app-only container:",
    "Validated application and RBL-header CRC:",
)
RUNTIME_FILES = {
    "launch.json",
    "supervisor.json",
    "state.json",
    "emulator.log",
    "scratch",
    ".launch.json.tmp",
    ".supervisor.json.tmp",
    ".state.json.tmp",
}
RUNTIME_UNLINK_ORDER = (
    ".launch.json.tmp",
    ".supervisor.json.tmp",
    ".state.json.tmp",
    "emulator.log",
    "launch.json",
    "state.json",
    "supervisor.json",
)


class LampError(Exception):
    pass


def absolute_path(value, base=None):
    path = Path(os.path.expanduser(str(value)))
    if not path.is_absolute():
        path = (base or Path.cwd()) / path
    return Path(os.path.abspath(path))


def inside(path, directory):
    return path == directory or directory in path.parents


def validate_portable_root():
    path = absolute_path(PORTABLE_ROOT)
    if not os.path.lexists(path):
        return path
    if path.is_symlink() or not path.is_dir():
        raise LampError("emulator-tmp must be a real directory, not a symlink")
    info = path.stat()
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise LampError("emulator-tmp must be owned by the user with mode 700")
    return path.resolve(strict=True)


def validate_runtime_path(value):
    path = absolute_path(value)
    expected = absolute_path(DEFAULT_RUNTIME)
    if path != expected:
        raise LampError("runtime path is fixed for this checkout")
    portable_root = validate_portable_root()
    if os.path.lexists(path):
        if path.is_symlink() or not path.is_dir():
            raise LampError("runtime must be a real directory, not a symlink")
        info = path.stat()
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise LampError("runtime must be owned by the user with mode 700")
        path = path.resolve(strict=True)
    else:
        path = portable_root / path.name
    if path.parent != portable_root or path.name != DEFAULT_RUNTIME.name:
        raise LampError("runtime must be the fixed portable directory")
    return path


@contextmanager
def lifecycle_lock():
    descriptor = os.open(SCRIPT_PATH, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def prepare_portable_root():
    if not os.path.lexists(PORTABLE_ROOT):
        try:
            PORTABLE_ROOT.mkdir(mode=0o700, exist_ok=False)
        except FileExistsError:
            pass
    validate_portable_root()


def check_setup_idle():
    if os.path.lexists(DEFAULT_RUNTIME):
        raise LampError("emulator runtime exists; run scripts/emulator/stop.sh before setup.sh")


def prepare_runtime():
    prepare_portable_root()
    path = validate_runtime_path(DEFAULT_RUNTIME)
    if os.path.lexists(path):
        raise LampError("runtime already exists; run stop first")
    try:
        path.mkdir(mode=0o700, exist_ok=False)
    except FileExistsError as error:
        raise LampError("runtime already exists; run stop first") from error
    try:
        (path / "scratch").mkdir(mode=0o700, exist_ok=False)
    except Exception:
        path.rmdir()
        raise
    return path


def prepare_input(value):
    if not isinstance(value, str) or not value.strip():
        raise LampError("app_image is missing or invalid in config.yaml")
    try:
        path = absolute_path(value, SCRIPT_DIR).resolve(strict=True)
        info = path.stat()
    except OSError as error:
        raise LampError("app_image does not resolve to a readable file in config.yaml") from error
    portable_root = absolute_path(PORTABLE_ROOT).resolve(strict=False)
    if inside(path, REPO_ROOT) and not inside(path, portable_root):
        raise LampError("repo-internal input must stay inside ignored emulator-tmp")
    if inside(path, absolute_path(DEFAULT_RUNTIME).resolve(strict=False)):
        raise LampError("input must not be inside the runtime directory")
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
        raise LampError("input must be a regular file owned by the user")
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise LampError("input must not be accessible by group or others")
    if info.st_size != CONTAINER_SIZE:
        raise LampError("input must be one complete BK7231N app container, not UF2 or a partial dump")
    return path


def yaml_module():
    try:
        import yaml
    except ImportError as error:
        raise LampError("PyYAML is required; install python3-yaml or use a Python environment with PyYAML") from error
    return yaml


def read_emulator_config(required=False):
    yaml_exists = os.path.lexists(CONFIG_PATH)
    legacy_exists = os.path.lexists(LEGACY_CONFIG_PATH)
    if yaml_exists and legacy_exists:
        raise LampError("both config.yaml and config.json exist; remove the obsolete file after verifying it")
    if not yaml_exists and not legacy_exists:
        if required:
            raise LampError("config.yaml is missing; run setup.sh and configure app_image")
        return {}
    path = CONFIG_PATH if yaml_exists else LEGACY_CONFIG_PATH
    info = path.lstat()
    if (path.is_symlink() or not stat.S_ISREG(info.st_mode) or
            info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
        raise LampError(
            "{} must be a private regular file owned by the user; "
            "run chmod 600 scripts/emulator/{} or rerun setup.sh".format(path.name, path.name)
        )
    return read_yaml(path) if yaml_exists else read_json(path)


def write_emulator_config(config):
    write_yaml(CONFIG_PATH, config)
    CONFIG_PATH.chmod(0o600)


def validate_emulator(value):
    if not isinstance(value, str) or not value.strip():
        raise LampError("emulator_path is missing; run setup.sh first")
    path = absolute_path(value, SCRIPT_DIR).resolve(strict=True)
    if not path.is_file() or not os.access(path, os.X_OK):
        raise LampError("emulator must be an executable file")
    return path


def prepare_emulator(value=None):
    candidate = value or read_emulator_config().get("emulator_path")
    if not candidate:
        raise LampError("emulator_path is missing; run setup.sh first")
    return validate_emulator(candidate)


def register_emulator(value, app_image=None):
    emulator = validate_emulator(value)
    yaml_exists = os.path.lexists(CONFIG_PATH)
    legacy_exists = os.path.lexists(LEGACY_CONFIG_PATH)
    if yaml_exists and legacy_exists:
        raise LampError("both config.yaml and config.json exist; remove the obsolete file after verifying it")
    for path in (CONFIG_PATH, LEGACY_CONFIG_PATH):
        if os.path.lexists(path):
            info = path.lstat()
            if path.is_symlink() or not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
                raise LampError("{} must be a regular file owned by the user".format(path.name))
            path.chmod(0o600)
    config = read_emulator_config()
    try:
        emulator_setting = str(emulator.relative_to(SCRIPT_DIR))
    except ValueError:
        emulator_setting = str(emulator)
    config["emulator_path"] = emulator_setting
    if app_image is not None:
        image = prepare_input(app_image)
        try:
            image_setting = str(image.relative_to(SCRIPT_DIR))
        except ValueError:
            image_setting = str(image)
        config["app_image"] = image_setting
    config.setdefault("app_image", None)
    args, environment, _max_insns, _realtime = emulator_settings(config)
    config["emulator_args"] = args
    config["emulator_env"] = environment
    config.pop("max_insns", None)
    config.pop("realtime", None)
    for key in ("expect_sha256", "wall_seconds", "ready_seconds"):
        config.setdefault(key, CONFIG_DEFAULTS[key])
    write_emulator_config(config)
    if legacy_exists and not yaml_exists:
        if read_yaml(CONFIG_PATH) != config:
            raise LampError("YAML migration verification failed; legacy config preserved")
        LEGACY_CONFIG_PATH.unlink()
    print("Emulator and local configuration are ready.")


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_bytes(path, data):
    temporary = path.with_name("." + path.name + ".tmp")
    descriptor = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def write_json(path, value):
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    write_bytes(path, data)


def dump_yaml(value):
    yaml = yaml_module()
    keys = [key for key in CONFIG_KEY_ORDER if key in value]
    keys.extend(sorted(set(value) - set(keys)))
    lines = []
    for key in keys:
        if key == "emulator_args":
            lines.append("{}: {}".format(key, json.dumps(value[key], ensure_ascii=False)))
        else:
            lines.append(yaml.safe_dump(
                {key: value[key]}, sort_keys=False, default_flow_style=False,
                allow_unicode=True, width=1000,
            ).rstrip())
    return "\n".join(lines) + "\n"


def write_yaml(path, value):
    write_bytes(path, dump_yaml(value).encode("utf-8"))


def read_yaml(path):
    yaml = yaml_module()
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = yaml.safe_load(handle)
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        raise LampError("invalid or unreadable YAML config") from error
    if not isinstance(value, dict):
        raise LampError("invalid YAML config")
    return value


def read_json(path):
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, ValueError) as error:
        raise LampError("invalid or unreadable JSON file") from error
    if not isinstance(value, dict):
        raise LampError("invalid runtime state")
    return value


def proc_details(pid):
    try:
        text = Path("/proc/{}/stat".format(pid)).read_text(encoding="utf-8")
        fields = text.rsplit(") ", 1)[1].split()
        return {"state": fields[0], "start_ticks": int(fields[19])}
    except (OSError, IndexError, ValueError):
        return None


def process_record(pid):
    details = proc_details(pid)
    if details is None:
        raise LampError("could not record emulator process identity")
    return {"pid": int(pid), "start_ticks": details["start_ticks"]}


def valid_process_record(record):
    return (isinstance(record, dict) and type(record.get("pid")) is int and
            type(record.get("start_ticks")) is int and record["pid"] > 1 and
            record["start_ticks"] >= 0)


def identity_matches(record):
    if not valid_process_record(record):
        return False
    details = proc_details(record["pid"])
    return bool(details and details["start_ticks"] == record["start_ticks"])


def process_alive(record):
    if not identity_matches(record):
        return False
    details = proc_details(record["pid"])
    if not details or details["state"] == "Z":
        return False
    try:
        return os.getpgid(record["pid"]) == record["pid"]
    except OSError:
        return False


def group_has_live_members(pgid):
    try:
        entries = list(Path("/proc").iterdir())
    except OSError:
        return True
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            text = (entry / "stat").read_text(encoding="utf-8")
            fields = text.rsplit(") ", 1)[1].split()
            if int(fields[2]) == pgid and fields[0] != "Z":
                return True
        except (OSError, IndexError, ValueError):
            continue
    return False


def signal_group(record, signal_number):
    if not valid_process_record(record):
        raise LampError("invalid recorded process state")
    pgid = record["pid"]
    details = proc_details(pgid)
    if details and details["start_ticks"] != record["start_ticks"]:
        raise LampError("recorded process identity changed; refusing to signal it")
    if not details:
        if group_has_live_members(pgid):
            raise LampError("process leader is missing; refusing to signal a possibly reused group")
        return
    try:
        os.killpg(pgid, signal_number)
    except ProcessLookupError:
        pass


def all_stopped(records):
    for record in records:
        if not valid_process_record(record):
            raise LampError("invalid recorded process state")
        if process_alive(record) or group_has_live_members(record["pid"]):
            return False
    return True


def wait_stopped(records, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if all_stopped(records):
            return True
        time.sleep(0.05)
    return all_stopped(records)


def cleanup_runtime(runtime):
    if not os.path.lexists(runtime):
        return
    if runtime.is_symlink() or not runtime.is_dir():
        raise LampError("runtime must be a real directory; leaving it unchanged")
    unknown = [entry for entry in runtime.iterdir() if entry.name not in RUNTIME_FILES]
    if unknown:
        raise LampError("runtime contains unrecognised files; leaving it unchanged")
    scratch = runtime / "scratch"
    if os.path.lexists(scratch):
        if scratch.is_symlink() or not scratch.is_dir():
            raise LampError("runtime scratch must be a real directory; leaving runtime unchanged")
        shutil.rmtree(scratch)
    for name in RUNTIME_UNLINK_ORDER:
        try:
            (runtime / name).unlink()
        except FileNotFoundError:
            pass
    runtime.rmdir()


def validate_process_records(records):
    for record in records:
        if not valid_process_record(record):
            raise LampError("incomplete or invalid recorded process state; runtime left unchanged")
        details = proc_details(record["pid"])
        if details and details["start_ticks"] != record["start_ticks"]:
            raise LampError("recorded process identity changed; runtime left unchanged")


def terminate_records(records):
    for signal_number, grace in ((signal.SIGINT, 8), (signal.SIGTERM, 3), (signal.SIGKILL, 2)):
        for record in records:
            signal_group(record, signal_number)
        if wait_stopped(records, grace):
            break
    if not all_stopped(records):
        raise LampError("emulator processes did not stop; runtime left unchanged")


def stop_runtime_locked():
    if not os.path.lexists(DEFAULT_RUNTIME):
        validate_runtime_path(DEFAULT_RUNTIME)
        print("Emulator is not running; no runtime present.")
        return
    runtime = validate_runtime_path(DEFAULT_RUNTIME)
    info = runtime.stat()
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise LampError("runtime must be owned by the user with mode 700")
    supervisor = read_json(runtime / "supervisor.json")
    state = read_json(runtime / "state.json")
    records = [supervisor, state.get("child")]
    validate_process_records(records)
    terminate_records(records)
    cleanup_runtime(runtime)
    print("Emulator stopped; private runtime removed.")


def stop_runtime():
    with lifecycle_lock():
        return stop_runtime_locked()


def cleanup_failed_start(runtime, process, supervisor_record):
    if process is None:
        cleanup_runtime(runtime)
        return
    if supervisor_record is None:
        supervisor_record = process_record(process.pid)
    state = read_json(runtime / "state.json")
    child = state.get("child")
    if child is None:
        raise LampError("incomplete child process state; runtime left unchanged")
    records = [supervisor_record, child]
    validate_process_records(records)
    terminate_records(records)
    cleanup_runtime(runtime)


def start_runtime_locked():
    runtime = None
    process = None
    supervisor_record = None
    try:
        config = read_emulator_config(required=True)
        source = prepare_input(config.get("app_image"))
        emulator = prepare_emulator(config.get("emulator_path"))
        expected_value = config.get("expect_sha256")
        if expected_value is not None and not isinstance(expected_value, str):
            raise LampError("expect_sha256 must be a string or null")
        expected = expected_value.lower() if expected_value is not None else None
        if expected is not None and (
                len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected)):
            raise LampError("expect_sha256 must contain exactly 64 hexadecimal characters")
        args, emulator_env, max_insns, realtime = emulator_settings(config)
        wall_seconds = config_integer(config, "wall_seconds", 1)
        ready_seconds = config_integer(config, "ready_seconds", 1)
        pinned = expected is not None
        actual = sha256_file(source)
        if pinned and not hmac.compare_digest(actual, expected):
            raise LampError("input SHA-256 does not match the approved identity")
        bwrap = "/usr/bin/bwrap"
        if not Path(bwrap).is_file() or not os.access(bwrap, os.X_OK):
            raise LampError("bwrap is required at /usr/bin/bwrap")
        if not pinned:
            print("warning: input identity is unpinned; SHA-256 is recorded for traceability only", file=sys.stderr)
        runtime_path = validate_runtime_path(DEFAULT_RUNTIME)
        command, launch_env = build_launch_command(
            args, emulator_env, source, emulator, runtime_path, bwrap,
        )
        runtime = prepare_runtime()

        launch = {
            "version": 1,
            "command": command,
            "env": launch_env,
            "input": str(source),
            "input_sha256": actual,
            "input_sha256_pinned": pinned,
            "input_size": CONTAINER_SIZE,
            "emulator": str(emulator),
            "emulator_sha256": sha256_file(emulator),
            "bwrap": bwrap,
            "runtime": str(runtime),
            "scratch": str(runtime / "scratch"),
            "max_insns": max_insns,
            "wall_seconds": wall_seconds,
            "realtime": realtime,
        }
        write_json(runtime / "launch.json", launch)
        write_json(runtime / "state.json", {
            "version": 1,
            "ready": False,
            "child": None,
            "exit_code": None,
            "limit": None,
            "kill_sent": False,
            "input_sha256": actual,
            "input_sha256_pinned": pinned,
            "input_size": CONTAINER_SIZE,
            "emulator_sha256": launch["emulator_sha256"],
            "max_insns": max_insns,
            "wall_seconds": wall_seconds,
        })

        log_path = runtime / "emulator.log"
        descriptor = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            process = subprocess.Popen(
                [sys.executable, str(SCRIPT_PATH), "_supervise", "--runtime", str(runtime)],
                stdin=subprocess.DEVNULL,
                stdout=descriptor,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                close_fds=True,
            )
        finally:
            os.close(descriptor)
        supervisor_record = process_record(process.pid)
        write_json(runtime / "supervisor.json", supervisor_record)

        deadline = time.monotonic() + ready_seconds
        while time.monotonic() < deadline:
            process.poll()
            state = read_json(runtime / "state.json")
            supervisor = read_json(runtime / "supervisor.json")
            child = state.get("child")
            if state.get("ready") and child and process_alive(supervisor) and process_alive(child):
                print("Emulator started; isolated runtime is ready.")
                return
            if state.get("exit_code") is not None or not process_alive(supervisor):
                raise LampError("emulator exited before start acceptance")
            time.sleep(0.05)
        raise LampError("timed out waiting for loader validation")
    except Exception as error:
        if process is not None:
            process.poll()
        if runtime is not None:
            try:
                cleanup_failed_start(runtime, process, supervisor_record)
            except Exception as cleanup_error:
                reason = str(error) if isinstance(error, LampError) else type(error).__name__
                cleanup_reason = (str(cleanup_error) if isinstance(cleanup_error, LampError)
                                  else type(cleanup_error).__name__)
                raise LampError(reason + "; cleanup also failed: " + cleanup_reason) from cleanup_error
        if process is not None:
            process.poll()
        raise


def start_runtime():
    with lifecycle_lock():
        return start_runtime_locked()


def markers_present(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return all(marker in text for marker in READY_MARKERS)


def supervise(runtime_value):
    runtime = validate_runtime_path(runtime_value)
    launch = read_json(runtime / "launch.json")
    state_path = runtime / "state.json"
    state = read_json(state_path)
    received = []

    def request_stop(signal_number, _frame):
        received.append(signal_number)

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)

    command = launch.get("command")
    environment = launch.get("env")
    if not isinstance(command, list) or not isinstance(environment, dict):
        raise LampError("invalid launch command or environment")
    child = subprocess.Popen(
        command,
        cwd=launch["scratch"],
        stdin=subprocess.DEVNULL,
        env=environment,
        start_new_session=True,
        close_fds=True,
    )
    state["child"] = process_record(child.pid)
    write_json(state_path, state)

    wall_deadline = time.monotonic() + launch["wall_seconds"]
    term_deadline = None
    kill_deadline = None
    kill_wait_deadline = None
    kill_sent = False
    while True:
        return_code = child.poll()
        if return_code is not None:
            state["exit_code"] = return_code
            write_json(state_path, state)
            return return_code

        now = time.monotonic()
        if received and term_deadline is None:
            signal_group(state["child"], received.pop(0))
            term_deadline = now + 5
        if now >= wall_deadline and term_deadline is None:
            state["limit"] = "wall"
            write_json(state_path, state)
            signal_group(state["child"], signal.SIGINT)
            term_deadline = now + 5
        if term_deadline is not None and now >= term_deadline and kill_deadline is None:
            signal_group(state["child"], signal.SIGTERM)
            kill_deadline = now + 2
        if kill_deadline is not None and now >= kill_deadline and not kill_sent:
            signal_group(state["child"], signal.SIGKILL)
            received.clear()
            kill_sent = True
            state["kill_sent"] = True
            state["exit_code"] = None
            write_json(state_path, state)
            kill_wait_deadline = now + 2
        if kill_sent and now >= kill_wait_deadline:
            state["exit_code"] = None
            write_json(state_path, state)
            return 124

        if not state.get("ready") and markers_present(runtime / "emulator.log"):
            state["ready"] = True
            write_json(state_path, state)
        time.sleep(0.05)


def config_integer(config, key, minimum):
    value = config.get(key, CONFIG_DEFAULTS[key])
    if type(value) is not int or value < minimum:
        raise LampError("{} must be an integer >= {}".format(key, minimum))
    return value


def emulator_settings(config):
    template = read_yaml(CONFIG_TEMPLATE_PATH)
    has_args = "emulator_args" in config
    has_env = "emulator_env" in config
    if has_args != has_env:
        raise LampError("emulator_args and emulator_env must be configured together")
    if has_args:
        if "max_insns" in config or "realtime" in config:
            raise LampError("legacy max_insns/realtime cannot be combined with emulator_args/emulator_env")
        args = config["emulator_args"]
        configured_env = config["emulator_env"]
        realtime = isinstance(args, list) and "--realtime" in args
    else:
        args = list(template.get("emulator_args", []))
        max_insns = config_integer(config, "max_insns", 0)
        realtime = config.get("realtime", CONFIG_DEFAULTS["realtime"])
        if type(realtime) is not bool:
            raise LampError("realtime must be a boolean")
        if realtime:
            args.insert(len(args) - 1, "--realtime")
        configured_env = {"EMU_MAX_INSNS": str(max_insns)}
    if (not isinstance(args, list) or not args or
            any(not isinstance(argument, str) or not argument or "\0" in argument
                for argument in args)):
        raise LampError("emulator_args must be a non-empty array of strings")
    if args.count("{app_image}") != 1:
        raise LampError("emulator_args must contain exactly one {app_image} argument")
    template_env = template.get("emulator_env")
    if not isinstance(template_env, dict) or not isinstance(configured_env, dict):
        raise LampError("emulator_env must be an object with string values")
    environment = dict(template_env)
    environment.update(configured_env)
    if any(not isinstance(key, str) or not key or "=" in key or "\0" in key or
           not isinstance(value, str) or "\0" in value
           for key, value in environment.items()):
        raise LampError("emulator_env must be an object with string values")
    maximum = environment.get("EMU_MAX_INSNS")
    if not isinstance(maximum, str) or not maximum.isascii() or not maximum.isdigit():
        raise LampError("emulator_env.EMU_MAX_INSNS must be a non-negative integer string")
    return list(args), environment, int(maximum), realtime


def resolve_template(value, replacements):
    for key, replacement in replacements.items():
        value = value.replace("{" + key + "}", replacement)
    if PLACEHOLDER_PATTERN.search(value):
        raise LampError("unknown placeholder in emulator configuration")
    return value


def build_launch_command(args, environment, source, emulator, runtime, bwrap):
    scratch = runtime / "scratch"
    replacements = {
        "app_image": str(source),
        "scratch": str(scratch),
        "runtime": str(runtime),
    }
    resolved_args = [resolve_template(argument, replacements) for argument in args]
    resolved_env = {
        key: resolve_template(value, replacements) for key, value in environment.items()
    }
    command = [
        bwrap,
        "--ro-bind", "/", "/",
        "--ro-bind", str(source), str(source),
        "--bind", str(scratch), str(scratch),
        "--proc", "/proc",
        "--dev", "/dev",
        "--unshare-net",
        "--unshare-pid",
        "--cap-drop", "ALL",
        "--die-with-parent",
        "--chdir", str(scratch),
        str(emulator),
    ]
    command.extend(resolved_args)
    return command, resolved_env


def build_parser():
    parser = argparse.ArgumentParser(prog="emulator-lamp")
    commands = parser.add_subparsers(dest="command", required=True)

    start = commands.add_parser("start", help="start a bounded isolated emulator")
    start.set_defaults(function=lambda args: start_runtime())

    stop = commands.add_parser("stop", help="stop the emulator and remove its private runtime")
    stop.set_defaults(function=lambda args: stop_runtime())

    idle = commands.add_parser("_check-idle")
    idle.set_defaults(function=lambda args: check_setup_idle())

    register = commands.add_parser("_register")
    register.add_argument("--emulator", required=True)
    register.add_argument("--app-image")
    register.set_defaults(function=lambda args: register_emulator(args.emulator, args.app_image))

    internal = commands.add_parser("_supervise")
    internal.add_argument("--runtime", required=True)
    internal.set_defaults(function=lambda args: supervise(args.runtime))
    return parser


def main():
    os.umask(0o077)
    args = build_parser().parse_args()
    try:
        return args.function(args) or 0
    except LampError as error:
        print("error: {}".format(error), file=sys.stderr)
        return 1
    except OSError as error:
        print("error: {}".format(error.strerror or "operating-system operation failed"), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
