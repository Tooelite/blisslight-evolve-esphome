#!/usr/bin/env python3
"""Integration tests for the public start/stop lifecycle using a fake emulator."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import tempfile
import time
import unittest

SCRIPT_DIR = Path(__file__).resolve().parent.parent
START = SCRIPT_DIR / "start.sh"
STOP = SCRIPT_DIR / "stop.sh"
HELPER = SCRIPT_DIR / "emulator_lamp.py"
SETUP = SCRIPT_DIR / "setup.sh"
CONTAINER_SIZE = 0x118F70

FAKE_EMULATOR = """#!/usr/bin/python3
import signal
import sys
import time

if "--help" in sys.argv:
    print("--app-only")
    raise SystemExit(0)

running = True
def stop(_signum, _frame):
    global running
    running = False

signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)
print("BK7231N app-only container: synthetic lifecycle fixture", flush=True)
print("Validated application and RBL-header CRC: synthetic lifecycle fixture", flush=True)
while running:
    time.sleep(0.05)
"""


@unittest.skipUnless(Path("/usr/bin/bwrap").exists(), "bwrap is required")
class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp(prefix="emulator-lamp-test-"))
        self.temp.chmod(0o700)
        self.input = self.temp / "input.rbl"
        self.input.write_bytes(b"\0" * CONTAINER_SIZE)
        self.input.chmod(0o600)
        self.input_hash = hashlib.sha256(self.input.read_bytes()).hexdigest()
        self.emulator = self.temp / "fake-emulator.py"
        self.emulator.write_text(FAKE_EMULATOR, encoding="utf-8")
        self.emulator.chmod(0o755)
        self.runtime = self.temp / "runtime"
        self.config_home = self.temp / "config"
        self.process_groups = []

    def tearDown(self):
        for pgid in self.process_groups:
            try:
                os.killpg(pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if self.runtime.exists():
            subprocess.run(
                [str(STOP), "--runtime", str(self.runtime)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=20,
                check=False,
            )
        shutil.rmtree(self.temp)

    def run_script(self, script, *arguments):
        environment = os.environ.copy()
        environment.pop("BEKENEMULATOR_BIN", None)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["XDG_CONFIG_HOME"] = str(self.config_home)
        return subprocess.run(
            [str(script), *map(str, arguments)],
            capture_output=True,
            text=True,
            timeout=30,
            env=environment,
            check=False,
        )

    def start(self, *extra, expected_hash=None, with_emulator_option=True):
        arguments = [
            "--input", self.input,
            "--runtime", self.runtime,
        ]
        if with_emulator_option:
            arguments.extend(("--emulator", self.emulator))
        arguments.extend((
            "--expect-sha256", expected_hash or self.input_hash,
            "--max-insns", "1000000",
            "--wall-seconds", "30",
            "--ready-seconds", "5",
        ))
        arguments.extend(extra)
        return self.run_script(START, *arguments)

    def register_emulator(self):
        return self.run_script(HELPER, "_register", "--emulator", self.emulator)

    def make_fake_source(self):
        source = self.temp / "source"
        (source / "src" / "beken").mkdir(parents=True)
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

    def test_start_stop_and_idempotent_stop(self):
        started = self.start()
        self.assertEqual(started.returncode, 0, started.stderr)
        state, supervisor = self.record_process_groups()
        self.assertTrue(state["ready"])
        self.assertEqual(state["input_sha256"], self.input_hash)

        duplicate = self.start()
        self.assertNotEqual(duplicate.returncode, 0)
        self.assertTrue(self.runtime.exists())

        stopped = self.run_script(STOP, "--runtime", self.runtime)
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertFalse(self.runtime.exists())
        for record in (state["child"], supervisor):
            with self.assertRaises(ProcessLookupError):
                os.killpg(record["pid"], 0)

        stopped_again = self.run_script(STOP, "--runtime", self.runtime)
        self.assertEqual(stopped_again.returncode, 0, stopped_again.stderr)

    def test_wrong_hash_is_rejected_without_disclosing_identity(self):
        result = self.start(expected_hash="0" * 64)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.runtime.exists())
        output = result.stdout + result.stderr
        self.assertNotIn(self.input_hash, output)
        self.assertNotIn(str(self.input), output)

    def test_input_permissions_are_enforced(self):
        self.input.chmod(0o644)
        result = self.start()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.runtime.exists())

    def test_registered_emulator_needs_no_export_or_option(self):
        registered = self.register_emulator()
        self.assertEqual(registered.returncode, 0, registered.stderr)
        config_dir = self.config_home / "blisslight-evolve-esphome"
        config_file = config_dir / "emulator.json"
        self.assertEqual(stat.S_IMODE(config_dir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(config_file.stat().st_mode), 0o600)

        started = self.start(with_emulator_option=False)
        self.assertEqual(started.returncode, 0, started.stderr)
        self.record_process_groups()
        stopped = self.run_script(STOP, "--runtime", self.runtime)
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertFalse(self.runtime.exists())

    @unittest.skipUnless(shutil.which("make"), "make is required")
    def test_setup_provisions_empty_config_and_is_idempotent(self):
        source = self.make_fake_source()
        self.assertFalse(self.config_home.exists())
        for _ in range(2):
            result = self.run_script(SETUP, "--existing-dir", source, "--jobs", "2")
            self.assertEqual(result.returncode, 0, result.stderr)

        config_dir = self.config_home / "blisslight-evolve-esphome"
        config_file = config_dir / "emulator.json"
        self.assertEqual(stat.S_IMODE(config_dir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(config_file.stat().st_mode), 0o600)
        config = json.loads(config_file.read_text(encoding="utf-8"))
        self.assertEqual(config["emulator"], str((source / "bekensim").resolve()))

        started = self.start(with_emulator_option=False)
        self.assertEqual(started.returncode, 0, started.stderr)
        self.record_process_groups()
        stopped = self.run_script(STOP, "--runtime", self.runtime)
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertFalse(self.runtime.exists())

    def test_missing_registration_fails_cleanly(self):
        result = self.start(with_emulator_option=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.runtime.exists())
        self.assertIn("run setup.sh", result.stderr)
        self.assertNotIn("export", result.stderr)

    def test_wall_limit_stops_emulator(self):
        started = self.start("--wall-seconds", "1")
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
        stopped = self.run_script(STOP, "--runtime", self.runtime)
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertFalse(self.runtime.exists())


if __name__ == "__main__":
    unittest.main()
