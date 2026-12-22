import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phone_harness import android
from phone_harness.transport import Unsupported

FAKE = ROOT / "tests" / "support" / "fake_adb.py"


@unittest.skipIf(os.name == "nt", "the fake adb is a POSIX script")
class SimulatedDevice(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        env = patch.dict(
            os.environ,
            {
                "HOME": tmp.name,
                "XDG_CONFIG_HOME": str(self.state / "config"),
                "XDG_STATE_HOME": str(self.state / "state"),
                "PHONE_HARNESS_ADB": str(FAKE),
                "PHONE_HARNESS_TELEMETRY": "0",
                "PHONE_HARNESS_NO_UPDATE_CHECK": "1",
                "FAKE_ADB_STATE": tmp.name,
            },
        )
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("ANDROID_SERIAL", None)
        os.environ.pop("PHONE_HARNESS_SESSION", None)

    def unplug(self, gone=True):
        flag = self.state / "unplugged"
        flag.write_text("") if gone else flag.unlink()

    def test_devices_lists_state_and_selection(self):
        (row,) = android.devices()
        self.assertEqual(
            (row["id"], row["state"], row["transport"], row["model"], row["selected"]),
            ("FAKE123", "device", "usb", "Fake Phone", True),
        )

    def test_a_disconnect_is_reported_and_the_next_command_reconnects(self):
        phone = android.Android()
        self.assertEqual(phone.send("screen.bounds")["w"], 200)
        self.unplug()
        with self.assertRaises(android.DeviceDisconnected) as caught:
            phone.send("nav.home")
        self.assertIn("disconnected", str(caught.exception))
        self.assertNotIn("ANDROID_SERIAL", os.environ)
        self.unplug(False)
        phone.send("nav.home")
        self.assertEqual(os.environ["ANDROID_SERIAL"], "FAKE123")

    def test_an_explicit_serial_survives_a_disconnect(self):
        phone = android.Android(serial="FAKE123")
        self.unplug()
        with self.assertRaises(android.DeviceDisconnected):
            phone.send("apps.current")
        self.assertEqual(os.environ["ANDROID_SERIAL"], "FAKE123")
        self.assertEqual(phone.send("session.state"), "offline")

    def test_non_ascii_text_is_refused_before_anything_is_typed(self):
        phone = android.Android()
        with self.assertRaises(Unsupported):
            phone.send("input.text", s="hola señor")
        self.assertNotIn("input text", (self.state / "log").read_text() if (self.state / "log").exists() else "")

    def test_mirror_opens_scrcpy_on_the_selected_phone_without_changing_settings(self):
        started = []

        def run(command, **kwargs):
            if command[0] != "scrcpy":
                return real(command, **kwargs)
            started.append(command)
            return subprocess.CompletedProcess(command, 0)

        real = subprocess.run
        with (
            patch.object(android.shutil, "which", return_value="/x/scrcpy"),
            patch.object(android.subprocess, "run", side_effect=run),
        ):
            self.assertEqual(android.cli(["mirror"]), 0)
            self.assertEqual(android.cli(["mirror", "NOPE"]), 1)
        (command,) = started
        self.assertEqual(command[:3], ["scrcpy", "-s", "FAKE123"])
        self.assertNotIn("--stay-awake", command)

    def test_the_smoke_script_runs_and_labels_simulated_hardware(self):
        out = self.state / "evidence"
        path = f"{FAKE.parent}{os.pathsep}/usr/bin{os.pathsep}/bin"
        run = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "android_smoke.py"), "--out", str(out)],
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, "PATH": path},
        )
        (report_path,) = out.glob("*/report.json")
        report = json.loads(report_path.read_text())
        statuses = {s["step"]: s["status"] for s in report["steps"]}
        self.assertEqual(report["hardware"], "emulated", run.stdout)
        self.assertEqual(statuses.pop("mirror stream"), "skipped", run.stdout)
        self.assertEqual(set(statuses.values()), {"passed"}, run.stdout)
        self.assertEqual(report["verdict"], "INCOMPLETE")
        self.assertEqual(run.returncode, 1)


if __name__ == "__main__":
    unittest.main()
