#!/usr/bin/env python3
"""Integration tests for the config-driven start/stop lifecycle."""

import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest

import yaml

SOURCE_SCRIPT_DIR = Path(__file__).resolve().parent.parent
CONTAINER_SIZE = 0x118F70
PREFLIGHT_COMMANDS = (
    "python3", "flock", "make", "g++", "grep", "mkdir", "chmod", "uname",
    "git", "mktemp", "mv", "rm",
)

FAKE_EMULATOR = """#!/usr/bin/python3
import signal
import sys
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
Path("emulator.scratch").write_text("disposable", encoding="utf-8")
print("BK7231N app-only container: synthetic lifecycle fixture", flush=True)
print("Validated application and RBL-header CRC: synthetic lifecycle fixture", flush=True)
while running:
    time.sleep(0.05)
"""

FAKE_STUBBORN_EMULATOR = """#!/usr/bin/python3
import signal
import time

signal.signal(signal.SIGINT, signal.SIG_IGN)
signal.signal(signal.SIGTERM, signal.SIG_IGN)
print("BK7231N app-only container: synthetic lifecycle fixture", flush=True)
print("Validated application and RBL-header CRC: synthetic lifecycle fixture", flush=True)
while True:
    time.sleep(0.05)
"""


@unittest.skipUnless(Path("/usr/bin/bwrap").exists(), "bwrap is required")
class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp(prefix="emulator-lamp-test-"))
        self.temp.chmod(0o700)
        self.home = self.temp / "home"
        self.home.mkdir(mode=0o700)
        self.repo_root = self.temp / "repo"
        self.script_dir = self.repo_root / "scripts" / "emulator"
        self.script_dir.mkdir(parents=True)
        for name in (
            "emulator_lamp.py", "start.sh", "stop.sh", "setup.sh", "preflight.sh",
            "config.example.yaml",
        ):
            shutil.copy2(SOURCE_SCRIPT_DIR / name, self.script_dir / name)
        self.start_path = self.script_dir / "start.sh"
        self.stop_path = self.script_dir / "stop.sh"
        self.helper_path = self.script_dir / "emulator_lamp.py"
        self.setup_path = self.script_dir / "setup.sh"
        self.config_path = self.script_dir / "config.yaml"
        self.legacy_config_path = self.script_dir / "config.json"
        self.build_tmp = self.script_dir / "emulator-tmp"
        self.state_root = self.home / ".local" / "state" / "blisslight-evolve-esphome"
        self.runtime = self.build_tmp / "runtime"

        self.input = self.temp / "input.rbl"
        self.input.write_bytes(b"\0" * CONTAINER_SIZE)
        self.input.chmod(0o600)
        self.input_hash = hashlib.sha256(self.input.read_bytes()).hexdigest()
        self.emulator = self.temp / "fake-emulator.py"
        self.write_fake(FAKE_EMULATOR)
        self.process_groups = []
        self.write_config()

    def tearDown(self):
        for pgid in self.process_groups:
            try:
                os.killpg(pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if self.runtime.exists():
            subprocess.run(
                [str(self.stop_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=20,
                check=False,
                env=self.script_environment(),
            )
        shutil.rmtree(self.temp)

    def write_fake(self, content):
        self.emulator.write_text(content, encoding="utf-8")
        self.emulator.chmod(0o755)

    def read_config(self):
        value = yaml.safe_load(self.config_path.read_text(encoding="utf-8"))
        self.assertIsInstance(value, dict)
        return value

    def write_config(self, **overrides):
        config = {
            "app_image": str(self.input),
            "emulator_path": str(self.emulator),
            "emulator_args": [
                "--app-only", "-chip", "BK7231N", "-key", "TUYA", "{app_image}",
            ],
            "emulator_env": {"EMU_MAX_INSNS": "0"},
            "expect_sha256": self.input_hash,
        }
        if self.config_path.exists():
            config = self.read_config()
        config.update(overrides)
        self.config_path.write_text(
            yaml.safe_dump(config, sort_keys=True, default_flow_style=False),
            encoding="utf-8",
        )
        self.config_path.chmod(0o600)

    def script_environment(self):
        environment = os.environ.copy()
        for name in (
            "BEKENEMULATOR_BIN", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
            "EMULATOR_MAX_INSNS", "EMULATOR_WALL_SECONDS", "CXX",
        ):
            environment.pop(name, None)
        environment["HOME"] = str(self.home)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        return environment

    def tool_environment(self, commands):
        fake_bin = Path(tempfile.mkdtemp(prefix="tool-path-", dir=self.temp))
        for name in commands:
            executable = shutil.which(name)
            if executable is None:
                self.skipTest("host tool is required for the PATH fixture: " + name)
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
        return environment, fake_bin

    def without_tools(self, *missing):
        commands = [name for name in PREFLIGHT_COMMANDS if name not in missing]
        return self.tool_environment(commands)

    def run_script(self, script, *arguments, environment=None):
        return subprocess.run(
            [str(script), *map(str, arguments)],
            capture_output=True,
            text=True,
            timeout=30,
            env=environment or self.script_environment(),
            check=False,
        )

    def start(self, *extra, expected_hash=None, with_expected_hash=True, wall_seconds=30):
        expected = (expected_hash or self.input_hash) if with_expected_hash else None
        self.write_config(
            expect_sha256=expected,
            emulator_env={"EMU_MAX_INSNS": "1000000"},
            wall_seconds=wall_seconds,
            ready_seconds=5,
        )
        return self.run_script(self.start_path, *extra)

    def stop(self):
        return self.run_script(self.stop_path)

    def register_emulator(self):
        return self.run_script(
            self.helper_path, "_register",
            "--emulator", self.emulator,
            "--app-image", self.input,
        )

    def make_fake_source(self):
        source = self.build_tmp / "BekenEmulator"
        (source / "src" / "beken").mkdir(parents=True)
        self.build_tmp.chmod(0o700)
        (source / "src" / "beken" / "beken_app_only.cpp").write_text(
            "/* public setup fixture */\n", encoding="utf-8"
        )
        (source / "Makefile").write_text(
            ".PHONY: cli tests\ncli:\n\t@:\ntests:\n\t@:\n", encoding="utf-8"
        )
        shutil.copy2(self.emulator, source / "bekensim")
        return source

    def record_process_groups(self):
        state = json.loads((self.runtime / "state.json").read_text(encoding="utf-8"))
        supervisor = json.loads((self.runtime / "supervisor.json").read_text(encoding="utf-8"))
        self.process_groups.extend((supervisor["pid"], state["child"]["pid"]))
        return state, supervisor

    def group_has_live_members(self, pgid):
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                fields = (entry / "stat").read_text(encoding="utf-8").rsplit(") ", 1)[1].split()
                if int(fields[2]) == pgid and fields[0] != "Z":
                    return True
            except (OSError, IndexError, ValueError):
                continue
        return False

    def assert_groups_stopped(self, records):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if not any(self.group_has_live_members(record["pid"]) for record in records):
                return
            time.sleep(0.05)
        self.assertFalse(any(self.group_has_live_members(record["pid"]) for record in records))

    def assert_record_alive(self, record):
        fields = (Path("/proc") / str(record["pid"]) / "stat").read_text().rsplit(") ", 1)[1].split()
        self.assertNotEqual(fields[0], "Z")
        self.assertEqual(int(fields[19]), record["start_ticks"])

    def test_start_stop_and_idempotent_stop(self):
        self.write_config(
            emulator_args=["--config-marker", "{app_image}"],
            emulator_env={"EMU_MAX_INSNS": "1000000", "CONFIG_MARKER": "from-json"},
            wall_seconds=30,
            ready_seconds=5,
        )
        started = self.run_script(self.start_path)
        self.assertEqual(started.returncode, 0, started.stderr)
        launch = json.loads((self.runtime / "launch.json").read_text(encoding="utf-8"))
        self.assertIn("--config-marker", launch["command"])
        self.assertEqual(launch["command"][-1], str(self.input.resolve()))
        self.assertEqual(launch["env"]["CONFIG_MARKER"], "from-json")
        state, supervisor = self.record_process_groups()
        self.assertTrue(state["ready"])
        self.assertTrue(state["input_sha256_pinned"])
        self.assertEqual(state["input_sha256"], self.input_hash)
        self.assertTrue((self.runtime / "scratch" / "emulator.scratch").is_file())
        self.assertEqual(self.runtime.parent, self.build_tmp)

        duplicate = self.start()
        self.assertNotEqual(duplicate.returncode, 0)
        self.assertTrue(self.runtime.exists())

        stopped = self.stop()
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertFalse(self.runtime.exists())
        self.assert_groups_stopped((state["child"], supervisor))
        repeated = self.stop()
        self.assertEqual(repeated.returncode, 0, repeated.stderr)
        self.assertIn("not running", repeated.stdout)

    def test_wrong_hash_is_rejected_without_disclosing_identity(self):
        result = self.start(expected_hash="0" * 64)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.runtime.exists())
        output = result.stdout + result.stderr
        self.assertNotIn(self.input_hash, output)
        self.assertNotIn(str(self.input), output)

    def test_start_without_expected_hash_is_allowed_but_unpinned(self):
        started = self.start(with_expected_hash=False)
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertIn("unpinned", started.stderr)
        state, _supervisor = self.record_process_groups()
        self.assertFalse(state["input_sha256_pinned"])
        self.assertEqual(state["input_sha256"], self.input_hash)
        self.assertEqual(self.stop().returncode, 0)
        self.assertFalse(self.runtime.exists())

    def test_input_permissions_are_enforced(self):
        self.input.chmod(0o644)
        result = self.start()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.runtime.exists())

    def test_local_config_registration_and_literal_no_argument_start(self):
        self.config_path.unlink()
        registered = self.register_emulator()
        self.assertEqual(registered.returncode, 0, registered.stderr)
        self.assertEqual(stat.S_IMODE(self.config_path.stat().st_mode), 0o600)
        config = self.read_config()
        self.assertEqual(config["app_image"], str(self.input.resolve()))
        self.assertEqual(config["emulator_path"], str(self.emulator.resolve()))
        self.assertEqual(config["emulator_args"][-1], "{app_image}")
        self.assertEqual(config["emulator_env"]["EMU_MAX_INSNS"], "0")
        self.assertNotIn("max_insns", config)
        self.assertNotIn("realtime", config)

        started = self.run_script(self.start_path)
        self.assertEqual(started.returncode, 0, started.stderr)
        state, _supervisor = self.record_process_groups()
        self.assertEqual(state["max_insns"], 0)
        self.assertEqual(state["wall_seconds"], 300)
        self.assertEqual(self.stop().returncode, 0)
        self.assertFalse(self.runtime.exists())

    def test_registration_repairs_existing_config_permissions(self):
        legacy = self.read_config()
        legacy.pop("emulator_args")
        legacy.pop("emulator_env")
        legacy.update(max_insns=0, realtime=False)
        self.config_path.unlink()
        self.legacy_config_path.write_text(json.dumps(legacy), encoding="utf-8")
        self.legacy_config_path.chmod(0o644)
        registered = self.register_emulator()
        self.assertEqual(registered.returncode, 0, registered.stderr)
        self.assertEqual(stat.S_IMODE(self.config_path.stat().st_mode), 0o600)
        self.assertFalse(self.legacy_config_path.exists())
        migrated = self.read_config()
        self.assertEqual(migrated["app_image"], legacy["app_image"])
        self.assertEqual(migrated["emulator_path"], legacy["emulator_path"])
        self.assertEqual(migrated["emulator_env"]["EMU_MAX_INSNS"], "0")
        self.assertNotIn("max_insns", migrated)
        self.assertNotIn("realtime", migrated)

    def test_setup_preflight_reports_missing_commands_without_side_effects(self):
        config_before = self.config_path.read_bytes()
        cases = [(name,) for name in PREFLIGHT_COMMANDS]
        cases.append(("flock", "git", "make", "g++", "mktemp"))
        for missing in cases:
            with self.subTest(missing=missing):
                environment, fake_bin = self.without_tools(*missing)
                if "flock" not in missing:
                    flock_path = fake_bin / "flock"
                    flock_path.unlink()
                    flock_path.write_text(
                        "#!/bin/sh\nprintf 'called\\n' > \"$0.called\"\nexit 99\n",
                        encoding="utf-8",
                    )
                    flock_path.chmod(0o755)
                result = self.run_script(
                    self.setup_path, "--app-image", self.input, environment=environment,
                )
                self.assertEqual(result.returncode, 1, result.stderr)
                if "flock" not in missing:
                    self.assertFalse((fake_bin / "flock.called").exists())
                output = result.stdout + result.stderr
                error_line = next(
                    line for line in output.splitlines() if line.startswith("error:")
                )
                self.assertIn("missing required command(s)", error_line)
                for name in missing:
                    self.assertIn(name, error_line)
                self.assertFalse(self.build_tmp.exists())
                self.assertFalse(self.runtime.exists())
                self.assertFalse(self.state_root.exists())
                self.assertEqual(self.config_path.read_bytes(), config_before)

        environment, _fake_bin = self.without_tools(*PREFLIGHT_COMMANDS)
        helped = self.run_script(self.setup_path, "--help", environment=environment)
        self.assertEqual(helped.returncode, 0, helped.stderr)
        self.assertIn("Usage:", helped.stdout)
        self.assertFalse(self.build_tmp.exists())
        self.assertFalse(self.state_root.exists())
        self.assertEqual(self.config_path.read_bytes(), config_before)

    def test_start_and_stop_report_missing_python(self):
        for script in (self.start_path, self.stop_path):
            with self.subTest(script=script.name):
                environment, _fake_bin = self.without_tools("python3")
                result = self.run_script(script, environment=environment)
                self.assertEqual(result.returncode, 1, result.stderr)
                output = result.stdout + result.stderr
                self.assertIn("missing required command(s)", output)
                self.assertIn("python3", output)
                self.assertFalse(self.runtime.exists())
                self.assertFalse(self.state_root.exists())

    def test_stop_does_not_require_setup_tools(self):
        environment, _fake_bin = self.tool_environment(("python3",))
        result = self.run_script(self.stop_path, environment=environment)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("not running", result.stdout)

    def test_existing_rebuild_does_not_require_clone_tools(self):
        self.make_fake_source()
        environment, _fake_bin = self.without_tools("git", "mktemp", "mv", "rm")
        result = self.run_script(self.setup_path, "--jobs", "2", environment=environment)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("make") and shutil.which("flock"), "make and flock are required")
    def test_setup_provisions_empty_config_and_is_idempotent(self):
        _source = self.make_fake_source()
        self.config_path.unlink()
        first = self.run_script(self.setup_path, "--app-image", self.input, "--jobs", "2")
        self.assertEqual(first.returncode, 0, first.stderr)
        second = self.run_script(self.setup_path, "--jobs", "2")
        self.assertEqual(second.returncode, 0, second.stderr)

        config = self.read_config()
        self.assertEqual(config["emulator_path"], "emulator-tmp/BekenEmulator/bekensim")
        self.assertEqual(config["app_image"], str(self.input.resolve()))
        self.assertIsNone(config["expect_sha256"])
        self.assertEqual(stat.S_IMODE(self.config_path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.build_tmp.stat().st_mode), 0o700)

        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        self.record_process_groups()
        self.assertEqual(self.stop().returncode, 0)
        self.assertFalse(self.runtime.exists())

    @unittest.skipUnless(shutil.which("make") and shutil.which("flock"), "make and flock are required")
    def test_setup_refuses_active_runtime_until_stop(self):
        self.make_fake_source()
        fake_bin = self.temp / "fake-bin"
        fake_bin.mkdir()
        make_called = self.temp / "make-called"
        fake_make = fake_bin / "make"
        fake_make.write_text(
            "#!/bin/sh\nprintf 'called\\n' >> " + shlex.quote(str(make_called)) + "\nexit 0\n",
            encoding="utf-8",
        )
        fake_make.chmod(0o755)
        environment = self.script_environment()
        environment["PATH"] = str(fake_bin) + os.pathsep + environment.get("PATH", "/usr/bin:/bin")

        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        state, supervisor = self.record_process_groups()
        config_before = self.config_path.read_bytes()
        refused = self.run_script(self.setup_path, "--jobs", "2", environment=environment)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("stop.sh", refused.stderr)
        self.assertFalse(make_called.exists())
        self.assertTrue(self.runtime.exists())
        self.assertEqual(self.config_path.read_bytes(), config_before)
        self.assert_record_alive(state["child"])
        self.assert_record_alive(supervisor)

        stopped = self.stop()
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        allowed = self.run_script(self.setup_path, "--jobs", "2", environment=environment)
        self.assertEqual(allowed.returncode, 0, allowed.stderr)
        self.assertTrue(make_called.is_file())

    def test_missing_registration_fails_cleanly(self):
        self.write_config(emulator_path=None)
        result = self.start()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.runtime.exists())
        self.assertIn("setup.sh", result.stderr)
        self.assertNotIn("export", result.stderr)

    def test_wall_limit_stops_emulator(self):
        started = self.start(wall_seconds=1)
        self.assertEqual(started.returncode, 0, started.stderr)
        self.record_process_groups()
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            state = json.loads((self.runtime / "state.json").read_text(encoding="utf-8"))
            if state.get("exit_code") is not None:
                break
            time.sleep(0.05)
        self.assertIsNotNone(state.get("exit_code"))
        self.assertEqual(state.get("limit"), "wall")
        self.assertEqual(self.stop().returncode, 0)
        self.assertFalse(self.runtime.exists())

    def test_post_spawn_failure_cleans_runtime_and_preserves_reason(self):
        self.write_fake("#!/usr/bin/python3\nraise SystemExit(7)\n")
        started = self.start()
        self.assertNotEqual(started.returncode, 0)
        self.assertFalse(self.runtime.exists())
        self.assertIn("exited before start acceptance", started.stderr)
        self.assertNotIn("cleanup also failed", started.stderr)

    def test_stop_refuses_unknown_runtime_files(self):
        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        self.record_process_groups()
        unknown = self.runtime / "unknown.txt"
        unknown.write_text("keep", encoding="utf-8")

        refused = self.stop()
        self.assertNotEqual(refused.returncode, 0)
        self.assertTrue(self.runtime.exists())
        self.assertTrue(unknown.exists())
        unknown.unlink()
        stopped = self.stop()
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertFalse(self.runtime.exists())

    def test_emulator_cannot_modify_control_files_or_input(self):
        self.write_fake("""#!/usr/bin/python3
import signal
import sys
import time
from pathlib import Path

running = True
def stop(_signum, _frame):
    global running
    running = False
signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)
runtime = Path.cwd().parent
paths = [runtime / name for name in ("launch.json", "supervisor.json", "state.json")]
paths.append(Path(sys.argv[-1]))
results = []
for path in paths:
    try:
        path.write_text("tampered", encoding="utf-8")
    except OSError:
        results.append(path.name + ":blocked")
    else:
        results.append(path.name + ":writable")
Path("tamper-result").write_text("\\n".join(results), encoding="utf-8")
print("BK7231N app-only container: synthetic lifecycle fixture", flush=True)
print("Validated application and RBL-header CRC: synthetic lifecycle fixture", flush=True)
while running:
    time.sleep(0.05)
""")
        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        self.record_process_groups()
        results = (self.runtime / "scratch" / "tamper-result").read_text(encoding="utf-8").splitlines()
        self.assertEqual(results, [
            "launch.json:blocked",
            "supervisor.json:blocked",
            "state.json:blocked",
            "input.rbl:blocked",
        ])
        self.assertEqual(hashlib.sha256(self.input.read_bytes()).hexdigest(), self.input_hash)
        json.loads((self.runtime / "state.json").read_text(encoding="utf-8"))
        json.loads((self.runtime / "supervisor.json").read_text(encoding="utf-8"))
        self.assertEqual(self.stop().returncode, 0)

    def test_stop_fails_closed_for_empty_or_missing_records(self):
        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        state, supervisor = self.record_process_groups()
        supervisor_path = self.runtime / "supervisor.json"
        state_path = self.runtime / "state.json"
        supervisor_bytes = supervisor_path.read_bytes()
        state_bytes = state_path.read_bytes()

        supervisor_path.write_bytes(b"")
        state_path.write_bytes(b"")
        refused = self.stop()
        self.assertNotEqual(refused.returncode, 0)
        self.assertNotIn("Emulator stopped", refused.stdout)
        self.assertTrue(self.runtime.exists())
        self.assert_record_alive(state["child"])
        self.assert_record_alive(supervisor)

        supervisor_path.write_bytes(supervisor_bytes)
        state_path.write_bytes(state_bytes)
        supervisor_path.unlink()
        refused = self.stop()
        self.assertNotEqual(refused.returncode, 0)
        self.assertTrue(self.runtime.exists())
        self.assert_record_alive(state["child"])
        self.assert_record_alive(supervisor)

        supervisor_path.write_bytes(supervisor_bytes)
        supervisor_path.chmod(0o600)
        state_path.chmod(0o600)
        stopped = self.stop()
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertFalse(self.runtime.exists())

    def test_concurrent_start_and_stop_are_serialized(self):
        self.write_fake("""#!/usr/bin/python3
import signal
import time

running = True
def stop(_signum, _frame):
    global running
    running = False
signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)
time.sleep(2)
print("BK7231N app-only container: synthetic lifecycle fixture", flush=True)
print("Validated application and RBL-header CRC: synthetic lifecycle fixture", flush=True)
while running:
    time.sleep(0.05)
""")
        started = subprocess.Popen(
            [str(self.start_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=self.script_environment(),
        )
        second = None
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                try:
                    state = json.loads((self.runtime / "state.json").read_text(encoding="utf-8"))
                    supervisor = json.loads((self.runtime / "supervisor.json").read_text(encoding="utf-8"))
                    if state.get("child"):
                        break
                except (OSError, ValueError):
                    pass
                if started.poll() is not None:
                    self.fail("start exited before concurrent stop: " + started.communicate()[1])
                time.sleep(0.02)
            else:
                self.fail("start did not publish process records")
            self.process_groups.extend((supervisor["pid"], state["child"]["pid"]))
            stopped = self.stop()
            stdout, stderr = started.communicate(timeout=10)
            self.assertEqual(started.returncode, 0, stderr)
            self.assertEqual(stopped.returncode, 0, stopped.stderr)
            self.assertFalse(self.runtime.exists())
            self.assert_groups_stopped((state["child"], supervisor))
        finally:
            if started.poll() is None:
                for pgid in self.process_groups:
                    try:
                        os.killpg(pgid, signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        pass
                started.communicate(timeout=10)

    def test_sigkill_preserves_limit_and_records_observed_exit(self):
        self.write_fake(FAKE_STUBBORN_EMULATOR)
        fake_bwrap = self.temp / "fake-bwrap.py"
        fake_bwrap.write_text("""#!/usr/bin/python3
import os
import sys

arguments = sys.argv[1:]
index = arguments.index("--chdir")
os.chdir(arguments[index + 1])
command = arguments[index + 2:]
os.execv(command[0], command)
""", encoding="utf-8")
        fake_bwrap.chmod(0o755)
        self.build_tmp.mkdir(parents=True, mode=0o700)
        self.build_tmp.chmod(0o700)
        self.runtime.mkdir(mode=0o700)
        scratch = self.runtime / "scratch"
        scratch.mkdir(mode=0o700)
        launch = {
            "version": 1,
            "command": [
                str(fake_bwrap), "--chdir", str(scratch),
                str(self.emulator), str(self.input.resolve()),
            ],
            "env": {
                "EMU_MAX_INSNS": "1000000",
                "PATH": "/usr/bin:/bin",
                "HOME": str(scratch),
                "TMPDIR": str(scratch),
                "LANG": "C",
            },
            "input": str(self.input.resolve()),
            "emulator": str(self.emulator),
            "bwrap": str(fake_bwrap),
            "runtime": str(self.runtime),
            "scratch": str(scratch),
            "max_insns": 1000000,
            "wall_seconds": 1,
            "realtime": False,
        }
        state = {
            "version": 1,
            "ready": True,
            "child": None,
            "exit_code": None,
            "limit": None,
            "kill_sent": False,
        }
        for name, value in (("launch.json", launch), ("state.json", state)):
            path = self.runtime / name
            path.write_text(json.dumps(value), encoding="utf-8")
            path.chmod(0o600)
        log_path = self.runtime / "emulator.log"
        descriptor = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            supervisor_process = subprocess.Popen(
                [sys.executable, str(self.helper_path), "_supervise", "--runtime", str(self.runtime)],
                stdin=subprocess.DEVNULL,
                stdout=descriptor,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                env=self.script_environment(),
            )
        finally:
            os.close(descriptor)
        self.process_groups.append(supervisor_process.pid)
        supervisor_fields = (Path("/proc") / str(supervisor_process.pid) / "stat").read_text().rsplit(") ", 1)[1].split()
        supervisor_record = {"pid": supervisor_process.pid, "start_ticks": int(supervisor_fields[19])}
        supervisor_path = self.runtime / "supervisor.json"
        supervisor_path.write_text(json.dumps(supervisor_record), encoding="utf-8")
        supervisor_path.chmod(0o600)

        try:
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                state = json.loads((self.runtime / "state.json").read_text(encoding="utf-8"))
                child = state.get("child")
                if child and child["pid"] not in self.process_groups:
                    self.process_groups.append(child["pid"])
                if state.get("kill_sent") and state.get("exit_code") is not None:
                    break
                time.sleep(0.05)
            self.assertTrue(state.get("kill_sent"), state)
            self.assertEqual(state.get("limit"), "wall")
            self.assertIsNotNone(state.get("exit_code"))
            self.assertNotEqual(state.get("exit_code"), 124)
            stopped = self.stop()
            self.assertEqual(stopped.returncode, 0, stopped.stderr)
            self.assertFalse(self.runtime.exists())
        finally:
            if self.runtime.exists():
                try:
                    state = json.loads((self.runtime / "state.json").read_text(encoding="utf-8"))
                    if state.get("child"):
                        self.process_groups.append(state["child"]["pid"])
                except (OSError, ValueError):
                    pass
                for pgid in self.process_groups:
                    try:
                        os.killpg(pgid, signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        pass
            try:
                supervisor_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                supervisor_process.kill()
                supervisor_process.wait(timeout=5)

    def test_stop_rejects_dangling_runtime_symlink(self):
        self.build_tmp.mkdir(parents=True, mode=0o700)
        self.build_tmp.chmod(0o700)
        self.runtime.symlink_to(self.temp / "absent", target_is_directory=True)
        result = self.stop()
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(os.path.lexists(self.runtime))
        self.assertNotIn("not running", result.stdout)
        self.runtime.unlink()

    @unittest.skipUnless(shutil.which("flock"), "flock is required")
    def test_failed_clone_rolls_back_only_owned_staging_directory(self):
        self.config_path.unlink()
        fake_bin = self.temp / "fake-bin"
        fake_bin.mkdir()
        fake_git = fake_bin / "git"
        fake_git.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        fake_git.chmod(0o755)
        environment = self.script_environment()
        environment["PATH"] = str(fake_bin) + os.pathsep + environment.get("PATH", "/usr/bin:/bin")

        result = self.run_script(
            self.setup_path, "--app-image", self.input, environment=environment,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.build_tmp / "BekenEmulator").exists())
        self.assertEqual(list(self.build_tmp.glob(".BekenEmulator.new.*")), [])
        self.assertFalse(self.config_path.exists())

    @unittest.skipUnless(shutil.which("flock"), "flock is required")
    def test_concurrent_setups_are_serialized_and_preserve_checkout(self):
        self.config_path.unlink()
        fake_bin = self.temp / "fake-bin"
        fake_bin.mkdir()
        calls = self.temp / "clone-calls"
        clone_started = self.temp / "clone-started"
        release_clone = self.temp / "release-clone"
        fake_git = fake_bin / "git"
        fake_git.write_text(f"""#!/bin/sh
if [ "$1" = clone ]; then
    printf 'clone\\n' >> {shlex.quote(str(calls))}
    destination=$4
    mkdir -p "$destination/src/beken"
    printf '/* public setup fixture */\\n' > "$destination/src/beken/beken_app_only.cpp"
    printf '.PHONY: cli tests\\ncli:\\n\\t@:\\ntests:\\n\\t@:\\n' > "$destination/Makefile"
    cat > "$destination/bekensim" <<'EOF'
#!/bin/sh
printf '%s\\n' '--app-only'
EOF
    chmod 755 "$destination/bekensim"
    if [ ! -e {shlex.quote(str(clone_started))} ]; then
        : > {shlex.quote(str(clone_started))}
        while [ ! -e {shlex.quote(str(release_clone))} ]; do sleep 0.05; done
    fi
fi
exit 0
""", encoding="utf-8")
        fake_git.chmod(0o755)
        fake_make = fake_bin / "make"
        fake_make.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake_make.chmod(0o755)
        environment = self.script_environment()
        environment["PATH"] = str(fake_bin) + os.pathsep + environment.get("PATH", "/usr/bin:/bin")
        command = [str(self.setup_path), "--app-image", str(self.input), "--jobs", "2"]
        first = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment,
        )
        second = None
        try:
            deadline = time.monotonic() + 5
            while not clone_started.exists() and time.monotonic() < deadline:
                if first.poll() is not None:
                    self.fail("first setup exited before clone: " + first.communicate()[1])
                time.sleep(0.02)
            self.assertTrue(clone_started.exists())
            second = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment,
            )
            time.sleep(0.3)
            self.assertIsNone(second.poll())
            self.assertEqual(len(calls.read_text(encoding="utf-8").splitlines()), 1)
            release_clone.touch()
            first_stdout, first_stderr = first.communicate(timeout=20)
            second_stdout, second_stderr = second.communicate(timeout=20)
            self.assertEqual(first.returncode, 0, first_stderr)
            self.assertEqual(second.returncode, 0, second_stderr)
            self.assertEqual(len(calls.read_text(encoding="utf-8").splitlines()), 1)
            self.assertTrue((self.build_tmp / "BekenEmulator" / "bekensim").is_file())
            self.assertEqual(list(self.build_tmp.glob(".BekenEmulator.new.*")), [])
        finally:
            release_clone.touch()
            for process in (first, second):
                if process is not None and process.poll() is None:
                    try:
                        process.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.communicate()


if __name__ == "__main__":
    unittest.main()
