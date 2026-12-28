#!/usr/bin/env python3
"""Bounded, network-isolated BK7231N app-only emulator lifecycle.

This implements only start/stop. It does not establish ESPHome API, GPIO/PWM,
bootloader, OTA, radio, or physical hardware acceptance.
"""

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time

CONTAINER_SIZE = 0x118F70
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
READY_MARKERS = (
    "BK7231N app-only container:",
    "Validated application and RBL-header CRC:",
)
RUNTIME_FILES = {
    "launch.json",
    "supervisor.json",
    "state.json",
    "emulator.log",
    ".launch.json.tmp",
    ".supervisor.json.tmp",
    ".state.json.tmp",
}


class LampError(Exception):
    pass


def absolute_path(value):
    return Path(os.path.abspath(os.path.expanduser(str(value))))


def inside(path, directory):
    return path == directory or directory in path.parents


def validate_runtime_path(value):
    path = absolute_path(value)
    if path.exists():
        if path.is_symlink() or not path.is_dir():
            raise LampError("runtime must be a real directory, not a symlink")
        path = path.resolve(strict=True)
    else:
        parent = path.parent.resolve(strict=True)
        path = parent / path.name
    if inside(path, REPO_ROOT) or path in (Path("/"), Path.home()):
        raise LampError("runtime must be an external private directory")
    return path


def prepare_runtime(value):
    path = validate_runtime_path(value)
    if path.exists():
        info = path.stat()
        if stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.geteuid():
            raise LampError("existing runtime must be owned by the user with mode 700")
        if any(path.iterdir()):
            raise LampError("runtime is not empty; run stop first or choose a new runtime")
    else:
        path.mkdir(mode=0o700, parents=True, exist_ok=False)
    return path


def prepare_input(value):
    path = absolute_path(value).resolve(strict=True)
    info = path.stat()
    if inside(path, REPO_ROOT):
        raise LampError("input must stay outside the repository")
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
        raise LampError("input must be a regular file owned by the user")
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise LampError("input must not be accessible by group or others")
    if info.st_size != CONTAINER_SIZE:
        raise LampError("input must be one complete BK7231N app container, not UF2 or a partial dump")
    return path


def config_directory():
    root = absolute_path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return root / "blisslight-evolve-esphome"


def prepare_config_directory(create=False):
    path = config_directory()
    if path.exists():
        if path.is_symlink() or not path.is_dir():
            raise LampError("emulator config directory must not be a symlink")
        info = path.stat()
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise LampError("emulator config directory must be owned by the user with mode 700")
    elif create:
        path.mkdir(mode=0o700, parents=True, exist_ok=False)
    return path


def read_emulator_config():
    directory = config_directory()
    if not directory.exists():
        return {}
    prepare_config_directory()
    path = directory / "emulator.json"
    if not path.exists():
        return {}
    info = path.lstat()
    if (path.is_symlink() or not stat.S_ISREG(info.st_mode) or
            info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
        raise LampError("emulator config must be a private regular file owned by the user")
    return read_json(path)


def validate_emulator(value):
    path = absolute_path(value).resolve(strict=True)
    if not path.is_file() or not os.access(path, os.X_OK):
        raise LampError("emulator must be an executable file")
    return path


def prepare_emulator(value):
    candidate = value or os.environ.get("BEKENEMULATOR_BIN")
    if not candidate:
        candidate = read_emulator_config().get("emulator")
    if not candidate:
        raise LampError("no emulator registered; run setup.sh first or pass --emulator")
    return validate_emulator(candidate)


def register_emulator(value):
    emulator = validate_emulator(value)
    directory = prepare_config_directory(create=True)
    config = read_emulator_config()
    config["emulator"] = str(emulator)
    path = directory / "emulator.json"
    write_json(path, config)
    path.chmod(0o600)
    print("Emulator registered; start.sh needs no environment export.")


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, value):
    temporary = path.with_name("." + path.name + ".tmp")
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def read_json(path):
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, ValueError) as error:
        raise LampError("invalid or unreadable JSON file") from error
    if not isinstance(value, dict):
        raise LampError("invalid runtime state")
    return value


def optional_json(path):
    return read_json(path) if path.exists() else None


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


def identity_matches(record):
    if not isinstance(record, dict) or not isinstance(record.get("pid"), int):
        return False
    details = proc_details(record["pid"])
    return bool(details and details["start_ticks"] == record.get("start_ticks"))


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


def group_exists(pgid):
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def signal_group(record, signal_number):
    if not record:
        return
    pgid = record.get("pid")
    if not isinstance(pgid, int) or pgid <= 1:
        raise LampError("invalid recorded process group")
    details = proc_details(pgid)
    if details and details["start_ticks"] != record.get("start_ticks"):
        raise LampError("recorded process identity changed; refusing to signal it")
    if not details and not group_exists(pgid):
        return
    try:
        os.killpg(pgid, signal_number)
    except ProcessLookupError:
        pass


def all_stopped(records):
    for record in records:
        if not record:
            continue
        if process_alive(record) or group_exists(record["pid"]):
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
    if not runtime.exists():
        return
    unknown = [entry for entry in runtime.iterdir() if entry.name not in RUNTIME_FILES]
    if unknown:
        raise LampError("runtime contains unrecognised files; leaving it unchanged")
    for name in RUNTIME_FILES:
        try:
            (runtime / name).unlink()
        except FileNotFoundError:
            pass
    runtime.rmdir()


def stop_runtime(value):
    runtime = validate_runtime_path(value)
    if not runtime.exists():
        print("Emulator is not running; no runtime present.")
        return

    supervisor = optional_json(runtime / "supervisor.json")
    state = optional_json(runtime / "state.json")
    child = state.get("child") if state else None
    records = [record for record in (supervisor, child) if record]
    for record in records:
        details = proc_details(record.get("pid", -1))
        if details and details["start_ticks"] != record.get("start_ticks"):
            raise LampError("recorded process identity changed; runtime left unchanged")

    for signal_number, grace in ((signal.SIGINT, 8), (signal.SIGTERM, 3), (signal.SIGKILL, 2)):
        for record in records:
            signal_group(record, signal_number)
        if wait_stopped(records, grace):
            break
    if not all_stopped(records):
        raise LampError("emulator processes did not stop; runtime left unchanged")

    cleanup_runtime(runtime)
    print("Emulator stopped; private runtime removed.")


def start_runtime(args):
    runtime = prepare_runtime(args.runtime)
    try:
        source = prepare_input(args.input)
        emulator = prepare_emulator(args.emulator)
        expected = args.expect_sha256.lower()
        if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
            raise LampError("--expect-sha256 must contain exactly 64 hexadecimal characters")
        actual = sha256_file(source)
        if not hmac.compare_digest(actual, expected):
            raise LampError("input SHA-256 does not match the approved identity")
        bwrap = "/usr/bin/bwrap"
        if not Path(bwrap).is_file() or not os.access(bwrap, os.X_OK):
            raise LampError("bwrap is required at /usr/bin/bwrap")

        launch = {
            "version": 1,
            "input": str(source),
            "input_sha256": actual,
            "input_size": CONTAINER_SIZE,
            "emulator": str(emulator),
            "emulator_sha256": sha256_file(emulator),
            "bwrap": bwrap,
            "runtime": str(runtime),
            "max_insns": args.max_insns,
            "wall_seconds": args.wall_seconds,
            "realtime": args.realtime,
        }
        write_json(runtime / "launch.json", launch)
        write_json(runtime / "state.json", {
            "version": 1,
            "ready": False,
            "child": None,
            "exit_code": None,
            "limit": None,
            "input_sha256": actual,
            "input_size": CONTAINER_SIZE,
            "emulator_sha256": launch["emulator_sha256"],
            "max_insns": args.max_insns,
            "wall_seconds": args.wall_seconds,
        })

        log_path = runtime / "emulator.log"
        descriptor = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            process = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "_supervise", "--runtime", str(runtime)],
                stdin=subprocess.DEVNULL,
                stdout=descriptor,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                close_fds=True,
            )
        finally:
            os.close(descriptor)
        write_json(runtime / "supervisor.json", process_record(process.pid))

        deadline = time.monotonic() + args.ready_seconds
        while time.monotonic() < deadline:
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
    except Exception:
        try:
            stop_runtime(runtime)
        except Exception as cleanup_error:
            raise LampError("start failed and runtime cleanup also failed") from cleanup_error
        raise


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

    command = [
        launch["bwrap"],
        "--dev-bind", "/", "/",
        "--unshare-net",
        "--die-with-parent",
        "--chdir", launch["runtime"],
        launch["emulator"],
        "--app-only",
        "-chip", "BK7231N",
        "-key", "TUYA",
    ]
    if launch["realtime"]:
        command.append("--realtime")
    command.append(launch["input"])

    environment = os.environ.copy()
    environment["EMU_MAX_INSNS"] = str(launch["max_insns"])
    child = subprocess.Popen(
        command,
        cwd=launch["runtime"],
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
        if kill_deadline is not None and now >= kill_deadline:
            signal_group(state["child"], signal.SIGKILL)
            kill_deadline = now + 2

        if not state.get("ready") and markers_present(runtime / "emulator.log"):
            state["ready"] = True
            write_json(state_path, state)
        time.sleep(0.05)


def positive_integer(value):
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def build_parser():
    parser = argparse.ArgumentParser(prog="emulator-lamp")
    commands = parser.add_subparsers(dest="command", required=True)

    start = commands.add_parser("start", help="start a bounded isolated emulator")
    start.add_argument("--input", required=True)
    start.add_argument("--runtime", required=True)
    start.add_argument("--emulator", help="optional emulator override; defaults to the setup registration")
    start.add_argument("--expect-sha256", required=True)
    start.add_argument("--max-insns", type=positive_integer,
                       default=int(os.environ.get("EMULATOR_MAX_INSNS", "200000000")))
    start.add_argument("--wall-seconds", type=positive_integer,
                       default=int(os.environ.get("EMULATOR_WALL_SECONDS", "300")))
    start.add_argument("--ready-seconds", type=positive_integer, default=15)
    start.add_argument("--realtime", action="store_true")
    start.set_defaults(function=start_runtime)

    stop = commands.add_parser("stop", help="stop the emulator and remove its private runtime")
    stop.add_argument("--runtime", required=True)
    stop.set_defaults(function=lambda args: stop_runtime(args.runtime))

    register = commands.add_parser("_register")
    register.add_argument("--emulator", required=True)
    register.set_defaults(function=lambda args: register_emulator(args.emulator))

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
