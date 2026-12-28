"""Focused integration tests for the small YAML reader and direct runner."""

import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

SOURCE_SCRIPT_DIR = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("emulator_run", SOURCE_SCRIPT_DIR / "emulator_run.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)

CONTAINER_SIZE = 0x118F70
FAKE_EMULATOR = """#!/usr/bin/python3
import json
import os
import signal
import socket
import sys
import threading
import time
from pathlib import Path

if "--help" in sys.argv:
    print("--app-only")
    raise SystemExit(0)

running = True
def stop(_signum, _frame):
    global running
    running = False

signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)
Path("argv.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
Path("env.json").write_text(json.dumps(dict(os.environ)), encoding="utf-8")
print("BK7231N app-only container: synthetic lifecycle fixture", flush=True)
print("Validated application and RBL-header CRC: synthetic fixture", flush=True)
if "--net-forward" in sys.argv:
    lport = int(sys.argv[sys.argv.index("--net-forward") + 1].split(":")[0])
    listener = socket.socket()
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", lport))
    listener.listen(4)
    def serve():
        while True:
            conn, _ = listener.accept()
            conn.sendall(b"ok\\n")
            conn.close()
    threading.Thread(target=serve, daemon=True).start()
while running:
    time.sleep(0.05)
"""

STUBBORN_EMULATOR = """#!/usr/bin/python3
import signal
import time

signal.signal(signal.SIGINT, signal.SIG_IGN)
signal.signal(signal.SIGTERM, signal.SIG_IGN)
print("BK7231N app-only container: synthetic lifecycle fixture", flush=True)
print("Validated application and RBL-header CRC: synthetic fixture", flush=True)
while True:
    time.sleep(0.05)
"""


@unittest.skipUnless(Path("/usr/bin/bwrap").exists() and shutil.which("timeout"), "bwrap and timeout are required")
class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp(prefix="emulator-run-test-"))
        self.temp.chmod(0o700)
        self.home = self.temp / "home"
        self.home.mkdir(mode=0o700)
        self.script_dir = self.temp / "repo/scripts/emulator"
        self.script_dir.mkdir(parents=True)
        for name in (
            "emulator_run.py", "start.sh", "stop.sh", "setup.sh", "preflight.sh",
            "config.example.yaml",
        ):
            shutil.copy2(SOURCE_SCRIPT_DIR / name, self.script_dir / name)
        self.start_path = self.script_dir / "start.sh"
        self.stop_path = self.script_dir / "stop.sh"
        self.setup_path = self.script_dir / "setup.sh"
        self.config_path = self.script_dir / "config.yaml"
        self.build_tmp = self.script_dir / "emulator-tmp"
        self.runtime = self.build_tmp / "runtime"
        self.input = self.temp / "input.rbl"
        self.input.write_bytes(b"\0" * CONTAINER_SIZE)
        self.input.chmod(0o600)
        self.input_hash = hashlib.sha256(self.input.read_bytes()).hexdigest()
        self.emulator = self.temp / "fake-emulator.py"
        self.write_fake(FAKE_EMULATOR)
        self.process_groups = []
        self.reset_config()

    def tearDown(self):
        for pgid in self.process_groups:
            try:
                os.killpg(pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if self.runtime.exists():
            subprocess.run([str(self.stop_path)], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=20, check=False,
                           env=self.script_environment())
        shutil.rmtree(self.temp)

    def base_config(self):
        return {
            "app_image": str(self.input),
            "emulator_path": str(self.emulator),
            "emulator_args": [
                "--app-only", "-chip", "BK7231N", "-key", "TUYA", "{app_image}",
            ],
            "emulator_env": {
                "EMU_MAX_INSNS": "0", "PATH": "/usr/bin:/bin",
                "HOME": "{scratch}", "TMPDIR": "{scratch}", "LANG": "C",
                "CONFIG_MARKER": "from-yaml",
            },
            "expect_sha256": self.input_hash,
            "wall_seconds": 30,
            "ready_seconds": 5,
        }

    def read_config(self):
        return runner.read_config(self.config_path)

    def write_config(self, **overrides):
        config = self.base_config()
        if self.config_path.exists():
            config = self.read_config()
        config.update(overrides)
        self.config_path.write_text(runner.dump_config(config), encoding="utf-8")
        self.config_path.chmod(0o600)

    def reset_config(self, **overrides):
        if self.config_path.exists():
            self.config_path.unlink()
        self.write_config(**overrides)

    def write_fake(self, content):
        self.emulator.write_text(content, encoding="utf-8")
        self.emulator.chmod(0o755)

    def script_environment(self):
        environment = os.environ.copy()
        environment["HOME"] = str(self.home)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        return environment

    def run_script(self, script, *arguments, environment=None):
        return subprocess.run(
            [str(script), *map(str, arguments)], capture_output=True, text=True,
            timeout=30, env=environment or self.script_environment(), check=False,
        )

    def start(self, **overrides):
        self.write_config(**overrides)
        return self.run_script(self.start_path)

    def stop(self):
        return self.run_script(self.stop_path)

    def record(self):
        record = json.loads((self.runtime / "process.json").read_text(encoding="utf-8"))
        self.process_groups.extend(entry["pid"] for entry in runner.all_records(record))
        return record

    def assert_group_stopped(self, record):
        records = runner.all_records(record)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if not any(runner.group_has_live_members(entry["pid"]) for entry in records):
                return
            time.sleep(0.05)
        for entry in records:
            self.assertFalse(runner.group_has_live_members(entry["pid"]))

    def make_fake_source(self):
        source = self.build_tmp / "BekenEmulator"
        (source / "src/beken").mkdir(parents=True)
        self.build_tmp.chmod(0o700)
        (source / "src/beken/beken_app_only.cpp").write_text("/* fixture */\n", encoding="utf-8")
        (source / "Makefile").write_text(
            ".PHONY: cli tests\ncli:\n\t@:\ntests:\n\t@:\n", encoding="utf-8",
        )
        shutil.copy2(self.emulator, source / "bekensim")
        return source

    def tool_environment(self, commands):
        fake_bin = Path(tempfile.mkdtemp(prefix="tool-path-", dir=self.temp))
        for name in commands:
            executable = shutil.which(name)
            if executable is None:
                self.skipTest("host tool is required: " + name)
            if name == "python3":
                (fake_bin / name).write_text(
                    "#!/bin/sh\nexec {} \"$@\"\n".format(shlex.quote(sys.executable)),
                    encoding="utf-8",
                )
                (fake_bin / name).chmod(0o755)
            else:
                (fake_bin / name).symlink_to(executable)
        environment = self.script_environment()
        environment["PATH"] = str(fake_bin)
        return environment

    def test_strict_yaml_roundtrip(self):
        expected = {
            "app_image": None,
            "emulator_path": "emulator-tmp/BekenEmulator/bekensim",
            "emulator_args": ["--app-only", "-chip", "BK7231N", "-key", "TUYA", "{app_image}"],
            "emulator_env": {
                "EMU_MAX_INSNS": "0", "PATH": "/usr/bin:/bin",
                "HOME": "{scratch}", "TMPDIR": "{scratch}", "LANG": "C",
            },
            "expect_sha256": None,
            "wall_seconds": 300,
            "ready_seconds": 15,
        }
        self.assertEqual(runner.read_config(SOURCE_SCRIPT_DIR / "config.example.yaml"), expected)
        config = self.base_config()
        self.config_path.write_text(runner.dump_config(config), encoding="utf-8")
        self.assertEqual(self.read_config(), config)

    def test_network_section_roundtrip_and_wiring(self):
        network = {
            "mode": "host", "host_address": "127.0.0.1", "port": 6053,
            "wifi_role": "auto", "wifi_ssid": "fixture-ssid",
            "wifi_passphrase": "fixture-passphrase",
        }
        self.reset_config(network=network)
        self.assertEqual(self.read_config()["network"], network)
        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        argv = json.loads((self.runtime / "scratch/argv.json").read_text(encoding="utf-8"))
        self.assertIn("--net-forward", argv)
        self.assertIn("6053:6053", argv)
        self.assertIn("--wifi-peer", argv)
        self.assertIn("auto", argv)
        self.assertIn("fixture-ssid", argv)
        self.assertIn("fixture-passphrase", argv)
        command, _ = runner.build_command(
            ["{app_image}"], {}, self.input, self.emulator, self.runtime, 30, network=network,
        )
        self.assertNotIn("--unshare-net", command)
        command, _ = runner.build_command(
            ["{app_image}"], {}, self.input, self.emulator, self.runtime, 30,
        )
        self.assertIn("--unshare-net", command)
        self.assertNotIn("--net-forward", command)
        self.assertEqual(self.stop().returncode, 0, "stop failed")
        self.assertFalse(self.runtime.exists())

    def test_network_validation_rejects_bad_values(self):
        bad_networks = (
            {"mode": "lan"},
            {"mode": "host", "host_address": "192.0.2.1"},
            {"mode": "host", "port": 0},
            {"mode": "host", "port": 70000},
            {"mode": "host", "wifi_role": "bogus"},
            {"mode": "host", "wifi_passphrase": "secret-fixture-pass"},
            {"mode": "host", "wifi_ssid": "fixture-ssid", "wifi_passphrase": "short"},
            {"mode": "lan", "host_address": "127.0.0.1"},
            {"mode": "host", "mdns_enabled": True},
            {"mode": "lan", "host_address": "192.0.2.1", "mdns_enabled": "yes"},
            {"mode": "lan", "host_address": "192.0.2.1", "mdns_enabled": True,
             "mdns_instance": "bad.name"},
        )
        for network in bad_networks:
            self.reset_config(network=network)
            result = self.run_script(self.start_path)
            self.assertNotEqual(result.returncode, 0, network)
            self.assertFalse(self.runtime.exists(), network)
            self.assertNotIn("secret-fixture-pass", result.stdout + result.stderr)
            self.assertNotIn("fixture-passphrase", result.stdout + result.stderr)

    def local_lan_address(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("192.0.2.1", 80))
            address = probe.getsockname()[0]
        finally:
            probe.close()
        if ipaddress.ip_address(address).is_loopback:
            self.skipTest("no non-loopback local address available")
        return address

    def test_lan_mode_publishes_and_mdns_answers(self):
        address = self.local_lan_address()
        network = {
            "mode": "lan", "host_address": address, "port": 6053,
            "mdns_enabled": True, "mdns_instance": "fixture-lamp",
        }
        self.reset_config(network=network)
        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        record = self.record()
        self.assertEqual(
            [helper["name"] for helper in record.get("helpers", [])],
            ["lan-proxy", "mdns-responder"],
        )
        client = socket.create_connection((address, 6053), timeout=5)
        self.assertEqual(client.recv(16), b"ok\n")
        client.close()
        qname = b"".join(
            bytes([len(label)]) + label.encode("ascii")
            for label in "_esphomelib._tcp.local".split(".")
        ) + b"\0"
        query = struct.pack(">HHHHHH", 0x1234, 0, 1, 0, 0, 0) + qname + struct.pack(">HH", 12, 1)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((address, 0))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(address))
        sock.settimeout(5)
        sock.sendto(query, ("224.0.0.251", 5353))
        response, _ = sock.recvfrom(4096)
        sock.close()
        self.assertIn(b"_esphomelib", response)
        self.assertIn(b"fixture-lamp", response)
        self.assertIn(socket.inet_aton(address), response)
        self.assertEqual(self.stop().returncode, 0, "stop failed")
        self.assertFalse(self.runtime.exists())
        self.assert_group_stopped(record)

    def test_start_stop_and_idempotent_stop(self):
        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        record = self.record()
        self.assertTrue(runner.process_alive(record))
        self.assertEqual(
            {path.name for path in self.runtime.iterdir()},
            {"process.json", "emulator.log", "scratch"},
        )
        argv = json.loads((self.runtime / "scratch/argv.json").read_text(encoding="utf-8"))
        environment = json.loads((self.runtime / "scratch/env.json").read_text(encoding="utf-8"))
        self.assertEqual(argv[-1], str(self.input.resolve()))
        self.assertEqual(environment["CONFIG_MARKER"], "from-yaml")

        duplicate = self.start()
        self.assertNotEqual(duplicate.returncode, 0)
        self.assertTrue(self.runtime.exists())
        stopped = self.stop()
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertFalse(self.runtime.exists())
        self.assert_group_stopped(record)
        repeated = self.stop()
        self.assertEqual(repeated.returncode, 0, repeated.stderr)
        self.assertIn("not running", repeated.stdout)

    def test_invalid_input_fails_before_runtime(self):
        self.config_path.unlink()
        result = self.run_script(self.start_path)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.runtime.exists())

        self.reset_config(app_image=None)
        result = self.run_script(self.start_path)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.runtime.exists())

        self.reset_config()
        self.input.chmod(0o644)
        result = self.run_script(self.start_path)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.runtime.exists())

        self.input.chmod(0o600)
        self.reset_config(expect_sha256="0" * 64)
        result = self.run_script(self.start_path)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.runtime.exists())
        output = result.stdout + result.stderr
        self.assertNotIn(self.input_hash, output)
        self.assertNotIn(str(self.input), output)

        self.reset_config()
        image_link = self.script_dir / "input-link.rbl"
        image_link.symlink_to(self.input)
        self.reset_config(app_image=str(image_link))
        result = self.run_script(self.start_path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("symlink", result.stderr)
        self.assertFalse(self.runtime.exists())

    def test_wall_limit_stops_emulator(self):
        self.write_fake(STUBBORN_EMULATOR)
        started = self.start(wall_seconds=1)
        self.assertEqual(started.returncode, 0, started.stderr)
        record = self.record()
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline and runner.group_has_live_members(record["pid"]):
            time.sleep(0.1)
        self.assertFalse(runner.group_has_live_members(record["pid"]))
        self.assertEqual(self.stop().returncode, 0)
        self.assertFalse(self.runtime.exists())

    def test_start_failure_cleans_runtime(self):
        self.write_fake("#!/usr/bin/python3\nraise SystemExit(7)\n")
        started = self.start()
        self.assertNotEqual(started.returncode, 0)
        self.assertFalse(self.runtime.exists())
        self.assertNotIn("cleanup also failed", started.stderr)

    def test_stop_refuses_unknown_runtime_files(self):
        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        record = self.record()
        unknown = self.runtime / "unknown.txt"
        unknown.write_text("keep", encoding="utf-8")
        refused = self.stop()
        self.assertNotEqual(refused.returncode, 0)
        self.assertTrue(unknown.exists())
        unknown.unlink()
        self.assertEqual(self.stop().returncode, 0)
        self.assertFalse(self.runtime.exists())

    def test_setup_provisions_yaml_and_refuses_active_runtime(self):
        self.make_fake_source()
        self.config_path.unlink()
        first = self.run_script(self.setup_path, "--app-image", self.input, "--jobs", "2")
        self.assertEqual(first.returncode, 0, first.stderr)
        config = self.read_config()
        self.assertEqual(config["emulator_path"], "emulator-tmp/BekenEmulator/bekensim")
        self.assertEqual(config["app_image"], str(self.input.resolve()))
        self.assertEqual(stat.S_IMODE(self.config_path.stat().st_mode), 0o600)
        self.assertFalse((self.script_dir / "config.json").exists())

        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        self.record()
        before = self.config_path.read_bytes()
        refused = self.run_script(self.setup_path, "--jobs", "2")
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(self.config_path.read_bytes(), before)
        self.assertTrue(self.runtime.exists())
        self.assertEqual(self.stop().returncode, 0)
        allowed = self.run_script(self.setup_path, "--jobs", "2")
        self.assertEqual(allowed.returncode, 0, allowed.stderr)

    def test_preflight_missing_commands_and_stop_without_timeout(self):
        environment = self.tool_environment(("python3",))
        started = self.run_script(self.start_path, environment=environment)
        self.assertEqual(started.returncode, 1)
        self.assertIn("timeout", started.stderr)
        self.assertFalse(self.runtime.exists())
        stopped = self.run_script(self.stop_path, environment=environment)
        self.assertEqual(stopped.returncode, 0, stopped.stderr)

        environment = self.tool_environment(())
        for script in (self.start_path, self.stop_path):
            result = self.run_script(script, environment=environment)
            self.assertEqual(result.returncode, 1)
            self.assertIn("python3", result.stderr)

    def test_concurrent_start_and_stop_are_serialized(self):
        self.write_fake(FAKE_EMULATOR.replace(
            'print("BK7231N app-only container:',
            'time.sleep(2)\nprint("BK7231N app-only container:',
        ))
        started = subprocess.Popen(
            [str(self.start_path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=self.script_environment(),
        )
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not (self.runtime / "process.json").exists():
                if started.poll() is not None:
                    self.fail("start exited before concurrent stop: " + started.communicate()[1])
                time.sleep(0.02)
            record = self.record()
            stopped = self.run_script(self.stop_path)
            stdout, stderr = started.communicate(timeout=10)
            self.assertEqual(started.returncode, 0, stderr)
            self.assertEqual(stopped.returncode, 0, stopped.stderr)
            self.assertFalse(self.runtime.exists())
            self.assert_group_stopped(record)
        finally:
            if started.poll() is None:
                started.kill()
                started.communicate()


if __name__ == "__main__":
    unittest.main()
