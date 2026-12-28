#!/usr/bin/env python3
"""Small config reader and direct launcher for the BK7231N emulator."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import threading
import time

CONTAINER_SIZE = 0x118F70
SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent
REPO_ROOT = SCRIPT_DIR.parent.parent
CONFIG_PATH = SCRIPT_DIR / "config.yaml"
TEMPLATE_PATH = SCRIPT_DIR / "config.example.yaml"
PORTABLE_ROOT = SCRIPT_DIR / "emulator-tmp"
RUNTIME = PORTABLE_ROOT / "runtime"
KEY_ORDER = (
    "app_image", "emulator_path", "emulator_args", "emulator_env",
    "expect_sha256", "wall_seconds", "ready_seconds",
)
NETWORK_KEYS = (
    "mode", "host_address", "port", "wifi_role", "wifi_ssid", "wifi_passphrase",
    "mdns_enabled", "mdns_instance",
)
WIFI_ROLES = ("auto", "sta", "ap")
HELPER_NAMES = ("lan-proxy", "mdns-responder")
MDNS_SERVICE = "_esphomelib._tcp.local"
MDNS_GROUP = "224.0.0.251"
MDNS_PORT = 5353
READY_MARKERS = (
    "BK7231N app-only container:",
    "Validated application and RBL-header CRC:",
)
ENV_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PLACEHOLDER = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")
PLAIN_SCALAR = re.compile(r"^[A-Za-z0-9_./:+-]+$")
RUNTIME_FILES = {"process.json", "emulator.log", "scratch"}


class RunError(Exception):
    pass


def absolute_path(value, base=None):
    path = Path(os.path.expanduser(str(value)))
    if not path.is_absolute():
        path = (base or Path.cwd()) / path
    return Path(os.path.abspath(path))


def inside(path, directory):
    return path == directory or directory in path.parents


def parse_scalar(text):
    text = text.strip()
    if not text:
        raise ValueError("empty value")
    if text.startswith("'"):
        if len(text) < 2 or not text.endswith("'"):
            raise ValueError("invalid quoted scalar")
        inner = text[1:-1]
        if "'" in inner.replace("''", ""):
            raise ValueError("invalid quoted scalar")
        return inner.replace("''", "'")
    if text[0] in "&*!|>@`":
        raise ValueError("unsupported YAML scalar")
    if text[0] in "[{\"":
        return json.loads(text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def read_config(path):
    result = {}
    section = None
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as error:
        raise RunError("config.yaml is missing or unreadable") from error
    for number, raw in enumerate(lines, 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        key, separator, text = line.partition(":")
        key = key.strip()
        try:
            if indent == 0:
                section = None
                if not separator or (key not in KEY_ORDER and key != "network") or key in result:
                    raise ValueError("invalid or duplicate top-level key")
                if text.strip():
                    if key == "network":
                        raise ValueError("network must be a map")
                    result[key] = parse_scalar(text)
                elif key in ("emulator_env", "network"):
                    result[key] = {}
                    section = key
                else:
                    raise ValueError("missing value")
            else:
                if indent != 2 or section is None:
                    raise ValueError("invalid indentation")
                if section == "emulator_env":
                    if (not separator or not ENV_KEY.fullmatch(key) or
                            key in result[section]):
                        raise ValueError("invalid or duplicate environment key")
                else:
                    if (not separator or key not in NETWORK_KEYS or
                            key in result[section]):
                        raise ValueError("invalid or duplicate network key")
                result[section][key] = parse_scalar(text)
        except ValueError as error:
            raise RunError("{}:{}: invalid config format".format(path.name, number)) from error
    if not result:
        raise RunError("config.yaml is empty")
    return result


def format_scalar(value):
    if value is None or type(value) in (bool, int, float):
        return json.dumps(value)
    if not isinstance(value, str):
        raise RunError("config values must be scalars, lists, or the environment map")
    if PLAIN_SCALAR.fullmatch(value) and value.lower() not in ("null", "true", "false"):
        try:
            json.loads(value)
        except json.JSONDecodeError:
            return value
    return json.dumps(value, ensure_ascii=False)


def dump_config(config):
    if set(config) - {"network"} != set(KEY_ORDER):
        raise RunError("config.yaml must contain exactly the documented keys")
    lines = []
    for key in KEY_ORDER:
        value = config[key]
        if key == "emulator_args":
            lines.append("{}: {}".format(key, json.dumps(value, ensure_ascii=False)))
        elif key == "emulator_env":
            if not isinstance(value, dict):
                raise RunError("emulator_env must be a map")
            lines.append("emulator_env:")
            for name in sorted(value):
                lines.append("  {}: {}".format(name, format_scalar(value[name])))
        else:
            lines.append("{}: {}".format(key, format_scalar(value)))
    network = config.get("network")
    if network is not None:
        if not isinstance(network, dict) or set(network) - set(NETWORK_KEYS):
            raise RunError("network must be a map of documented keys")
        lines.append("network:")
        for key in NETWORK_KEYS:
            if key in network:
                lines.append("  {}: {}".format(key, format_scalar(network[key])))
    return "\n".join(lines) + "\n"


def write_atomic(path, data):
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


def write_config(path, config):
    write_atomic(path, dump_config(config).encode("utf-8"))
    path.chmod(0o600)


def write_json(path, value):
    write_atomic(path, (json.dumps(value, sort_keys=True) + "\n").encode("utf-8"))


def read_json(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RunError("invalid or unreadable process record") from error
    if not isinstance(value, dict):
        raise RunError("invalid process record")
    return value


def validate_private_config(path):
    info = path.lstat()
    if (path.is_symlink() or not stat.S_ISREG(info.st_mode) or
            info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
        raise RunError(
            "config.yaml must be a private regular file owned by the user; "
            "run chmod 600 scripts/emulator/config.yaml"
        )


def read_local_config(required=True):
    if not os.path.lexists(CONFIG_PATH):
        if required:
            raise RunError("config.yaml is missing; run setup.sh and configure app_image")
        return {}
    validate_private_config(CONFIG_PATH)
    return read_config(CONFIG_PATH)


def validate_settings(config, template):
    args = config.get("emulator_args", template["emulator_args"])
    configured_env = config.get("emulator_env", {})
    if not isinstance(configured_env, dict):
        raise RunError("emulator_env must be a map")
    environment = dict(template["emulator_env"])
    environment.update(configured_env)
    if (not isinstance(args, list) or not args or
            any(not isinstance(arg, str) or not arg or "\0" in arg for arg in args)):
        raise RunError("emulator_args must be a non-empty array of strings")
    if args.count("{app_image}") != 1:
        raise RunError("emulator_args must contain exactly one {app_image} argument")
    if not isinstance(environment, dict) or any(
            not isinstance(key, str) or not ENV_KEY.fullmatch(key) or
            not isinstance(value, str) or "\0" in value
            for key, value in environment.items()):
        raise RunError("emulator_env must contain string names and values")
    maximum = environment.get("EMU_MAX_INSNS")
    if not isinstance(maximum, str) or not maximum.isascii() or not maximum.isdigit():
        raise RunError("EMU_MAX_INSNS must be a non-negative integer string")
    limits = {}
    for key in ("wall_seconds", "ready_seconds"):
        value = config.get(key, template[key])
        if type(value) is not int or value < 1:
            raise RunError("{} must be a positive integer".format(key))
        limits[key] = value
    expected = config.get("expect_sha256", template["expect_sha256"])
    if expected is not None:
        if (not isinstance(expected, str) or len(expected) != 64 or
                any(char not in "0123456789abcdefABCDEF" for char in expected)):
            raise RunError("expect_sha256 must be null or 64 hexadecimal characters")
        expected = expected.lower()
    return args, environment, limits["wall_seconds"], limits["ready_seconds"], expected, validate_network(config.get("network"))


def validate_network(network):
    if network is None:
        return None
    if not isinstance(network, dict) or set(network) - set(NETWORK_KEYS):
        raise RunError("network must be a map of documented keys")
    mode = network.get("mode", "host")
    if mode not in ("host", "lan"):
        raise RunError('network.mode must be "host" or "lan"')
    host_address = network.get("host_address", "127.0.0.1")
    try:
        address = ipaddress.ip_address(host_address)
    except ValueError:
        raise RunError("network.host_address must be an IP address") from None
    if address.version != 4:
        raise RunError("network.host_address must be an IPv4 address")
    if mode == "host" and not address.is_loopback:
        raise RunError("network.host_address must be a loopback address in host mode")
    if mode == "lan" and address.is_loopback:
        raise RunError("network.host_address must be a non-loopback LAN address in lan mode")
    port = network.get("port", 6053)
    if type(port) is not int or not 1 <= port <= 65535:
        raise RunError("network.port must be an integer in 1..65535")
    role = network.get("wifi_role", "auto")
    if role not in WIFI_ROLES:
        raise RunError("network.wifi_role must be one of: " + ", ".join(WIFI_ROLES))
    ssid = network.get("wifi_ssid")
    if ssid is not None and (not isinstance(ssid, str) or not ssid or "\0" in ssid):
        raise RunError("network.wifi_ssid must be null or a non-empty string")
    passphrase = network.get("wifi_passphrase")
    if passphrase is not None:
        if ssid is None:
            raise RunError("network.wifi_passphrase requires network.wifi_ssid")
        if (not isinstance(passphrase, str) or "\0" in passphrase or
                not 8 <= len(passphrase) <= 63):
            raise RunError("network.wifi_passphrase must be a WPA2 passphrase of 8 to 63 characters")
    mdns_enabled = network.get("mdns_enabled", False)
    if type(mdns_enabled) is not bool:
        raise RunError("network.mdns_enabled must be true or false")
    if mdns_enabled and mode != "lan":
        raise RunError("network.mdns_enabled requires network.mode lan")
    instance = network.get("mdns_instance", "blisslight-evolve")
    if mdns_enabled and (not isinstance(instance, str) or not instance.isascii() or
            any(char in instance for char in ".\0")):
        raise RunError("network.mdns_instance must be a single ASCII DNS label")
    return {
        "mode": mode, "host_address": host_address, "port": port,
        "wifi_role": role, "wifi_ssid": ssid, "wifi_passphrase": passphrase,
        "mdns_enabled": mdns_enabled, "mdns_instance": instance,
    }


def prepare_input(value):
    if not isinstance(value, str) or not value.strip():
        raise RunError("app_image is missing or invalid in config.yaml")
    try:
        candidate = absolute_path(value, SCRIPT_DIR)
        if candidate.is_symlink():
            raise RunError("input must not be a symlink")
        path = candidate.resolve(strict=True)
        info = path.stat()
    except OSError as error:
        raise RunError("app_image does not resolve to a readable file") from error
    portable = absolute_path(PORTABLE_ROOT).resolve(strict=False)
    if inside(path, REPO_ROOT) and not inside(path, portable):
        raise RunError("repo-internal input must stay inside ignored emulator-tmp")
    if inside(path, absolute_path(RUNTIME).resolve(strict=False)):
        raise RunError("input must not be inside the runtime directory")
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
        raise RunError("input must be a regular file owned by the user")
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise RunError("input must not be accessible by group or others")
    if info.st_size != CONTAINER_SIZE:
        raise RunError("input must be one complete BK7231N app container")
    return path


def prepare_emulator(value):
    if not isinstance(value, str) or not value.strip():
        raise RunError("emulator_path is missing; run setup.sh first")
    try:
        path = absolute_path(value, SCRIPT_DIR).resolve(strict=True)
    except OSError as error:
        raise RunError("emulator_path does not resolve") from error
    if not path.is_file() or not os.access(path, os.X_OK):
        raise RunError("emulator must be an executable file")
    return path


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def portable_root(create):
    if not os.path.lexists(PORTABLE_ROOT):
        if not create:
            return None
        try:
            PORTABLE_ROOT.mkdir(mode=0o700, exist_ok=False)
        except FileExistsError:
            pass
    info = PORTABLE_ROOT.lstat()
    if (PORTABLE_ROOT.is_symlink() or not stat.S_ISDIR(info.st_mode) or
            info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700):
        raise RunError("emulator-tmp must be a real directory owned by the user with mode 700")
    return PORTABLE_ROOT.resolve(strict=True)


def validate_runtime(path):
    if path != RUNTIME:
        raise RunError("invalid runtime path")
    info = path.lstat()
    if (path.is_symlink() or not stat.S_ISDIR(info.st_mode) or
            info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700):
        raise RunError("runtime must be a real directory owned by the user with mode 700")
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
        raise RunError("could not record emulator process identity")
    return {"pid": int(pid), "start_ticks": details["start_ticks"]}


def all_records(record):
    records = [record]
    helpers = record.get("helpers")
    if helpers:
        records.extend(helpers)
    return records


def valid_record(record):
    if not (isinstance(record, dict) and type(record.get("pid")) is int and
            type(record.get("start_ticks")) is int and record["pid"] > 1 and
            record["start_ticks"] >= 0):
        return False
    helpers = record.get("helpers")
    if helpers is None:
        return True
    if not isinstance(helpers, list):
        return False
    names = [helper.get("name") if isinstance(helper, dict) else None for helper in helpers]
    if any(name not in HELPER_NAMES for name in names) or len(set(names)) != len(names):
        return False
    return all(valid_record(helper) for helper in helpers)


def single_alive(record):
    details = proc_details(record["pid"])
    if not details or details["start_ticks"] != record["start_ticks"] or details["state"] == "Z":
        return False
    try:
        return os.getpgid(record["pid"]) == record["pid"]
    except OSError:
        return False


def process_alive(record):
    if not valid_record(record):
        return False
    return any(single_alive(entry) for entry in all_records(record))


def group_has_live_members(pgid):
    try:
        entries = list(Path("/proc").iterdir())
    except OSError:
        return True
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / "stat").read_text(encoding="utf-8").rsplit(") ", 1)[1].split()
            if int(fields[2]) == pgid and fields[0] != "Z":
                return True
        except (OSError, IndexError, ValueError):
            continue
    return False


def signal_group(record, signal_number):
    if not valid_record(record):
        raise RunError("invalid recorded process state")
    for entry in all_records(record):
        details = proc_details(entry["pid"])
        if details and details["start_ticks"] != entry["start_ticks"]:
            raise RunError("process identity changed; refusing to signal it")
        if not details and group_has_live_members(entry["pid"]):
            raise RunError("process leader is missing; refusing to signal a possibly reused group")
        try:
            os.killpg(entry["pid"], signal_number)
        except ProcessLookupError:
            pass


def stopped(record):
    if not valid_record(record):
        raise RunError("invalid recorded process state")
    return (not process_alive(record) and
            not any(group_has_live_members(entry["pid"]) for entry in all_records(record)))


def wait_stopped(record, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if stopped(record):
            return True
        time.sleep(0.05)
    return stopped(record)


def terminate(record):
    for signal_number, grace in ((signal.SIGINT, 5), (signal.SIGTERM, 3), (signal.SIGKILL, 2)):
        signal_group(record, signal_number)
        if wait_stopped(record, grace):
            return
    raise RunError("emulator processes did not stop; runtime left unchanged")


def cleanup_runtime(runtime):
    validate_runtime(runtime)
    unknown = [entry for entry in runtime.iterdir() if entry.name not in RUNTIME_FILES]
    if unknown:
        raise RunError("runtime contains unrecognised files; leaving it unchanged")
    scratch = runtime / "scratch"
    if os.path.lexists(scratch):
        if scratch.is_symlink() or not scratch.is_dir():
            raise RunError("runtime scratch must be a real directory")
        shutil.rmtree(scratch)
    for name in ("process.json", "emulator.log"):
        try:
            (runtime / name).unlink()
        except FileNotFoundError:
            pass
    runtime.rmdir()


def resolve(value, replacements):
    for key, replacement in replacements.items():
        value = value.replace("{" + key + "}", replacement)
    if PLACEHOLDER.search(value):
        raise RunError("unknown placeholder in emulator configuration")
    return value


def build_command(args, environment, source, emulator, runtime, wall_seconds, network=None):
    timeout = shutil.which("timeout")
    bwrap = "/usr/bin/bwrap"
    if not timeout or not Path(bwrap).is_file() or not os.access(bwrap, os.X_OK):
        raise RunError("timeout and /usr/bin/bwrap are required")
    scratch = runtime / "scratch"
    replacements = {
        "app_image": str(source), "scratch": str(scratch), "runtime": str(runtime),
    }
    resolved_args = [resolve(argument, replacements) for argument in args]
    resolved_env = {key: resolve(value, replacements) for key, value in environment.items()}
    namespace_flags = [] if network is not None else ["--unshare-net"]
    command = [
        timeout, "--foreground", "--signal=INT", "--kill-after=5s",
        "{}s".format(wall_seconds),
        bwrap,
        "--ro-bind", "/", "/",
        "--ro-bind", str(source), str(source),
        "--bind", str(scratch), str(scratch),
        "--proc", "/proc", "--dev", "/dev",
    ]
    command.extend(namespace_flags)
    command.extend([
        "--unshare-pid", "--cap-drop", "ALL",
        "--die-with-parent", "--chdir", str(scratch), str(emulator),
    ])
    command.extend(resolved_args)
    if network is not None:
        if network["wifi_ssid"] is not None:
            command.extend(["--wifi-peer", network["wifi_role"], "--wifi-ssid", network["wifi_ssid"]])
            if network["wifi_passphrase"] is not None:
                command.extend(["--wifi-pass", network["wifi_passphrase"]])
        command.extend(["--net-forward", "{0}:{0}".format(network["port"])])
    return command, resolved_env


def markers_present(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return all(marker in text for marker in READY_MARKERS)


def publication_ready(network):
    if network is None:
        return True
    try:
        sock = socket.create_connection(
            (network["host_address"], network["port"]), timeout=1)
        sock.close()
        return True
    except OSError:
        return False


def parse_endpoint(value):
    host, separator, port = value.rpartition(":")
    if not separator or not host or not port.isdigit() or not 1 <= int(port) <= 65535:
        raise RunError("endpoint must be HOST:PORT with a port in 1..65535")
    return host, int(port)


def relay(source, destination):
    try:
        while True:
            data = source.recv(65536)
            if not data:
                break
            destination.sendall(data)
    except OSError:
        pass
    finally:
        for sock in (source, destination):
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def lan_proxy(listen, target):
    listen_host, listen_port = parse_endpoint(listen)
    target_host, target_port = parse_endpoint(target)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind((listen_host, listen_port))
    listener.listen(16)
    listener.settimeout(0.5)
    stopping = {"flag": False}

    def handle_stop(_signum, _frame):
        stopping["flag"] = True

    signal.signal(signal.SIGINT, handle_stop)
    signal.signal(signal.SIGTERM, handle_stop)
    print("lan-proxy listening on {}:{} forwarding to {}:{}".format(
        listen_host, listen_port, target_host, target_port), flush=True)
    while not stopping["flag"]:
        try:
            client, _ = listener.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        try:
            upstream = socket.create_connection((target_host, target_port), timeout=5)
        except OSError:
            client.close()
            continue
        threading.Thread(target=relay, args=(client, upstream), daemon=True).start()
        threading.Thread(target=relay, args=(upstream, client), daemon=True).start()
    listener.close()


def encode_name(name):
    out = b""
    for label in name.split("."):
        out += bytes([len(label)]) + label.encode("ascii")
    return out + b"\0"


def read_name(message, offset):
    labels = []
    while True:
        length = message[offset]
        if length == 0:
            return ".".join(labels), offset + 1
        labels.append(message[offset + 1:offset + 1 + length].decode("ascii", "replace"))
        offset += 1 + length


def build_mdns_response(message, address, port, instance_fqdn, host_fqdn):
    if len(message) < 12:
        return None
    query_id, flags, qdcount = struct.unpack(">HHH", message[:6])
    if flags & 0x8000 or qdcount < 1:
        return None
    offset = 12
    name = qtype = None
    try:
        for _ in range(qdcount):
            name, offset = read_name(message, offset)
            qtype, _qclass = struct.unpack(">HH", message[offset:offset + 4])
            offset += 4
    except (IndexError, struct.error):
        return None
    question_section = message[12:offset]
    answers = []
    if qtype == 12 and name == MDNS_SERVICE:
        answers.append((MDNS_SERVICE, 12, 1, 120, encode_name(instance_fqdn)))
        answers.append((instance_fqdn, 33, 0x8001, 120,
                        struct.pack(">HHH", 0, 0, port) + encode_name(host_fqdn)))
        answers.append((host_fqdn, 1, 0x8001, 120, socket.inet_aton(address)))
    elif qtype == 33 and name == instance_fqdn:
        answers.append((instance_fqdn, 33, 0x8001, 120,
                        struct.pack(">HHH", 0, 0, port) + encode_name(host_fqdn)))
        answers.append((host_fqdn, 1, 0x8001, 120, socket.inet_aton(address)))
    elif qtype == 1 and name == host_fqdn:
        answers.append((host_fqdn, 1, 0x8001, 120, socket.inet_aton(address)))
    else:
        return None
    header = struct.pack(">HHHHHH", query_id, 0x8400, 1, len(answers), 0, 0)
    answer_section = b""
    for owner, rtype, rclass, ttl, rdata in answers:
        answer_section += (encode_name(owner) +
                           struct.pack(">HHIH", rtype, rclass, ttl, len(rdata)) + rdata)
    return header + question_section + answer_section


def mdns_responder(address, port, instance):
    instance_fqdn = instance + "." + MDNS_SERVICE
    host_fqdn = instance + ".local"
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("", MDNS_PORT))
    membership = struct.pack("4s4s", socket.inet_aton(MDNS_GROUP), socket.inet_aton("0.0.0.0"))
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
    sock.settimeout(0.5)
    stopping = {"flag": False}

    def handle_stop(_signum, _frame):
        stopping["flag"] = True

    signal.signal(signal.SIGINT, handle_stop)
    signal.signal(signal.SIGTERM, handle_stop)
    print("mdns-responder advertising {} on {}:{} via {}".format(
        instance_fqdn, address, port, MDNS_SERVICE), flush=True)
    while not stopping["flag"]:
        try:
            message, sender = sock.recvfrom(4096)
        except socket.timeout:
            continue
        except OSError:
            break
        response = build_mdns_response(message, address, port, instance_fqdn, host_fqdn)
        if response:
            sock.sendto(response, sender)
    sock.close()


def start_helper(name, arguments, log_descriptor, scratch, environment):
    process = subprocess.Popen(
        [sys.executable, str(SCRIPT_PATH)] + arguments,
        cwd=scratch, stdin=subprocess.DEVNULL,
        stdout=log_descriptor, stderr=subprocess.STDOUT,
        env=environment, start_new_session=True, close_fds=True,
    )
    record = process_record(process.pid)
    record["name"] = name
    return record


def start():
    with lifecycle_lock():
        config = read_local_config()
        template = read_config(TEMPLATE_PATH)
        args, environment, wall_seconds, ready_seconds, expected, network = validate_settings(config, template)
        source = prepare_input(config.get("app_image"))
        emulator = prepare_emulator(config.get("emulator_path"))
        actual = sha256_file(source)
        if expected and not hmac.compare_digest(actual, expected):
            raise RunError("input SHA-256 does not match the configured pin")
        if not expected:
            print("warning: input identity is unpinned", file=sys.stderr)
        if network is not None:
            probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((network["host_address"], network["port"]))
            except OSError as error:
                raise RunError("network port {} on {} is unavailable".format(
                    network["port"], network["host_address"])) from error
            finally:
                probe.close()
            if network["mdns_enabled"]:
                probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    probe.bind(("", MDNS_PORT))
                    membership = struct.pack(
                        "4s4s", socket.inet_aton(MDNS_GROUP), socket.inet_aton("0.0.0.0"))
                    probe.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
                except OSError as error:
                    raise RunError("mdns UDP port {} is unavailable".format(MDNS_PORT)) from error
                finally:
                    probe.close()
        runtime = absolute_path(RUNTIME)
        command, resolved_env = build_command(
            args, environment, source, emulator, runtime, wall_seconds, network,
        )
        portable_root(True)
        if os.path.lexists(runtime):
            raise RunError("runtime already exists; run stop first")
        log_path = runtime / "emulator.log"
        descriptor = None
        process = None
        record = None
        helpers = []
        created = False
        try:
            runtime.mkdir(mode=0o700, exist_ok=False)
            created = True
            scratch = runtime / "scratch"
            scratch.mkdir(mode=0o700)
            descriptor = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            if network is not None and network["mode"] == "lan":
                helpers.append(start_helper("lan-proxy", [
                    "lan-proxy",
                    "--listen", "{}:{}".format(network["host_address"], network["port"]),
                    "--target", "127.0.0.1:{}".format(network["port"]),
                ], descriptor, scratch, resolved_env))
            if network is not None and network["mdns_enabled"]:
                helpers.append(start_helper("mdns-responder", [
                    "mdns-responder",
                    "--address", network["host_address"],
                    "--port", str(network["port"]),
                    "--instance", network["mdns_instance"],
                ], descriptor, scratch, resolved_env))
            process = subprocess.Popen(
                command, cwd=scratch, stdin=subprocess.DEVNULL,
                stdout=descriptor, stderr=subprocess.STDOUT,
                env=resolved_env, start_new_session=True, close_fds=True,
            )
            record = process_record(process.pid)
            if helpers:
                record["helpers"] = helpers
            write_json(runtime / "process.json", record)
            deadline = time.monotonic() + ready_seconds
            while time.monotonic() < deadline:
                if markers_present(log_path) and process_alive(record) and publication_ready(network):
                    if network is not None and network["mode"] == "lan":
                        print("Emulator started; LAN publication on {}:{} is active.".format(
                            network["host_address"], network["port"]))
                    elif network is not None:
                        print("Emulator started; host publication on {}:{} is active.".format(
                            network["host_address"], network["port"]))
                    else:
                        print("Emulator started; isolated runtime is ready.")
                    return
                if process.poll() is not None:
                    raise RunError("emulator exited before start acceptance")
                time.sleep(0.05)
            raise RunError("timed out waiting for loader validation")
        except Exception as error:
            try:
                for helper in helpers:
                    try:
                        terminate(helper)
                    except RunError:
                        pass
                if process is not None:
                    record = record or process_record(process.pid)
                    terminate(record)
                if created:
                    cleanup_runtime(runtime)
            except Exception as cleanup_error:
                raise RunError("{}; cleanup also failed: {}".format(error, cleanup_error)) from error
            raise
        finally:
            if descriptor is not None:
                os.close(descriptor)


def stop():
    with lifecycle_lock():
        if portable_root(False) is None or not os.path.lexists(RUNTIME):
            print("Emulator is not running; no runtime present.")
            return
        runtime = validate_runtime(absolute_path(RUNTIME))
        record = read_json(runtime / "process.json")
        terminate(record)
        cleanup_runtime(runtime)
        print("Emulator stopped; private runtime removed.")


def check_idle():
    if os.path.lexists(RUNTIME):
        raise RunError("emulator runtime exists; run stop.sh before setup.sh")


def register(emulator_value, app_image=None):
    emulator = prepare_emulator(emulator_value)
    if os.path.lexists(CONFIG_PATH):
        info = CONFIG_PATH.lstat()
        if CONFIG_PATH.is_symlink() or not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
            raise RunError("config.yaml must be a regular file owned by the user")
        CONFIG_PATH.chmod(0o600)
    config = read_local_config(required=False)
    template = read_config(TEMPLATE_PATH)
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
    for key in KEY_ORDER:
        config.setdefault(key, template[key])
    configured_env = config.get("emulator_env", {})
    if not isinstance(configured_env, dict):
        raise RunError("emulator_env must be a map")
    config["emulator_env"] = dict(template["emulator_env"])
    config["emulator_env"].update(configured_env)
    validate_settings(config, template)
    write_config(CONFIG_PATH, config)
    print("Emulator and local YAML configuration are ready.")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(prog="emulator-run")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("start")
    commands.add_parser("stop")
    commands.add_parser("check-idle")
    register_parser = commands.add_parser("register")
    register_parser.add_argument("--emulator", required=True)
    register_parser.add_argument("--app-image")
    proxy_parser = commands.add_parser("lan-proxy")
    proxy_parser.add_argument("--listen", required=True)
    proxy_parser.add_argument("--target", required=True)
    mdns_parser = commands.add_parser("mdns-responder")
    mdns_parser.add_argument("--address", required=True)
    mdns_parser.add_argument("--port", required=True, type=int)
    mdns_parser.add_argument("--instance", required=True)
    args = parser.parse_args()
    try:
        if args.command == "start":
            start()
        elif args.command == "stop":
            stop()
        elif args.command == "check-idle":
            check_idle()
        elif args.command == "lan-proxy":
            lan_proxy(args.listen, args.target)
        elif args.command == "mdns-responder":
            mdns_responder(args.address, args.port, args.instance)
        else:
            register(args.emulator, args.app_image)
        return 0
    except RunError as error:
        print("error: {}".format(error), file=sys.stderr)
        return 1
    except OSError as error:
        print("error: {}".format(error.strerror or "operating-system operation failed"), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
