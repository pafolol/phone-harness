import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phone_harness.android import Android

SETTINGS = "com.android.settings"
MARKER = "phsmoke"
SEARCH_WORDS = ("search", "buscar")


def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError("capture is not a PNG")
    return struct.unpack(">II", data[16:24])


def words(phone):
    return sorted(n["text"] or n["desc"] for n in phone.send("tree") if n["text"] or n["desc"])


class Skipped(Exception):
    pass


class Smoke:
    def __init__(self, out):
        self.out = out
        self.phone = Android()
        self.results = []

    def shot(self, name):
        path, bounds = self.phone.send("screen.capture", path=str(self.out / f"{name}.png"))
        return Path(path).read_bytes(), bounds

    def step(self, name, fn):
        try:
            self.results.append({"step": name, "status": "passed", "evidence": fn()})
        except Skipped as e:
            self.results.append({"step": name, "status": "skipped", "evidence": str(e)})
        except Exception as e:
            self.results.append({"step": name, "status": "failed", "evidence": str(e)[:300]})
        r = self.results[-1]
        print(f"{r['status']:<8} {name}: {r['evidence']}", flush=True)
        return r["status"] == "passed"

    def device(self):
        state = self.phone.send("session.state")
        if state != "ready":
            raise AssertionError(f"phone is {state}; connect it and unlock the screen")

        def prop(key):
            return self.phone.send("raw", cmd=f"getprop {key}").strip()

        adb_id = os.environ["ANDROID_SERIAL"]
        self.info = {
            "adb_id": adb_id,
            "model": prop("ro.product.model"),
            "manufacturer": prop("ro.product.manufacturer"),
            "android": prop("ro.build.version.release"),
            "transport": "wifi" if ":" in adb_id or adb_id.startswith("adb-") else "usb",
            "emulated": "1" in (prop("ro.kernel.qemu"), prop("ro.boot.qemu")),
        }
        return self.info

    def capture(self):
        data, bounds = self.shot("01-capture")
        size = png_size(data)
        if sorted(size) != sorted((bounds["w"], bounds["h"])):
            raise AssertionError(f"capture is {size}, screen is {bounds['w']}x{bounds['h']}")
        return f"01-capture.png {size[0]}x{size[1]}, {len(data)} bytes"

    def inspect(self):
        nodes = self.phone.send("tree")
        (self.out / "02-tree.json").write_text(json.dumps(nodes, indent=1))
        if len(nodes) < 3:
            raise AssertionError(f"only {len(nodes)} nodes")
        return f"02-tree.json, {len(nodes)} nodes"

    def launch(self):
        self.phone.send("apps.launch", name=SETTINGS)
        time.sleep(1.5)
        current = self.phone.send("apps.current")
        self.shot("03-launched")
        if current != SETTINGS:
            raise AssertionError(f"front app is {current}")
        return f"front app is {current}, 03-launched.png"

    def swipe(self):
        bounds = self.phone.send("screen.require")
        before = words(self.phone)
        self.phone.send("input.scroll", x=bounds["w"] / 2, y=bounds["h"] / 2, dy=-bounds["h"] * 0.4, dx=0)
        time.sleep(1.0)
        after = words(self.phone)
        self.shot("04-swiped")
        if before == after:
            raise AssertionError("the visible text did not change after the swipe")
        return f"{len(set(after) - set(before))} new labels on screen, 04-swiped.png"

    def type_text(self):
        def search():
            return next(
                (
                    n
                    for n in self.phone.send("tree")
                    if any(w in (n["desc"] + " " + n["text"] + " " + n["id"]).lower() for w in SEARCH_WORDS)
                ),
                None,
            )

        bounds = self.phone.send("screen.require")
        node = search()
        if node is None:
            self.phone.send("input.scroll", x=bounds["w"] / 2, y=bounds["h"] / 2, dy=bounds["h"] * 0.6, dx=0)
            time.sleep(1.0)
            node = search()
        if node is None:
            raise Skipped("no search control found in Settings; tap and typing not checked")
        self.phone.send("input.tap", x=node["x"], y=node["y"])
        time.sleep(1.5)
        self.phone.send("input.text", s=MARKER)
        time.sleep(1.0)
        seen = [w for w in words(self.phone) if MARKER in w.lower()]
        self.shot("05-typed")
        if not seen:
            raise AssertionError("typed text is not in the UI tree")
        return f"tapped search, typed text read back: {seen[0]!r}, 05-typed.png"

    def navigate(self):
        for _ in range(3):
            self.phone.send("nav.back")
        self.phone.send("nav.home")
        time.sleep(1.0)
        current = self.phone.send("apps.current")
        self.shot("06-home")
        if current == SETTINGS:
            raise AssertionError("still in Settings after Home")
        return f"front app is {current}, 06-home.png"

    def stream(self):
        if not shutil.which("scrcpy"):
            raise Skipped("scrcpy is not installed")
        video = self.out / "07-stream.mp4"
        run = subprocess.run(
            [
                "scrcpy",
                "-s",
                self.info["adb_id"],
                "--no-window",
                "--no-audio",
                "--record",
                str(video),
                "--time-limit",
                "4",
            ],
            capture_output=True,
            text=True,
            timeout=45,
        )
        if run.returncode or not video.exists() or video.stat().st_size < 1000:
            raise AssertionError((run.stderr or run.stdout).strip()[-200:] or "no video recorded")
        return f"07-stream.mp4, {video.stat().st_size} bytes from scrcpy"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a connected Android phone end to end.")
    parser.add_argument("--device", help="adb id, as `phone-harness android devices` shows it")
    parser.add_argument("--out", default=str(ROOT / "evidence"))
    args = parser.parse_args(argv)
    if args.device:
        os.environ["ANDROID_SERIAL"] = args.device
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path(args.out) / stamp
    out.mkdir(parents=True)
    smoke = Smoke(out)
    if smoke.step("device", smoke.device):
        for name, fn in [
            ("screen capture", smoke.capture),
            ("ui inspection", smoke.inspect),
            ("app launch", smoke.launch),
            ("swipe input", smoke.swipe),
            ("tap and text input", smoke.type_text),
            ("navigation", smoke.navigate),
            ("mirror stream", smoke.stream),
        ]:
            smoke.step(name, fn)
    statuses = {r["status"] for r in smoke.results}
    verdict = "FAILED" if "failed" in statuses else "INCOMPLETE" if "skipped" in statuses else "PASSED"
    info = getattr(smoke, "info", None)
    kind = "none" if info is None else "emulated" if info["emulated"] else "physical"
    report = {
        "verdict": verdict,
        "hardware": kind,
        "time": stamp,
        "device": info,
        "steps": smoke.results,
        "not_checked": ["mirror window on the Mac", "mouse control in the window", "keyboard control in the window"],
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(f"\n{verdict} on {kind} hardware. Evidence: {out}")
    print("Not checked by this script: " + ", ".join(report["not_checked"]))
    return 0 if verdict == "PASSED" else 1


if __name__ == "__main__":
    sys.exit(main())
