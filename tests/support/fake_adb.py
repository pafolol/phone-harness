#!/usr/bin/env python3
import os
import struct
import sys
import zlib
from pathlib import Path

state = Path(os.environ["FAKE_ADB_STATE"])
args = sys.argv[1:]
serial = "FAKE123"


def read(name, default=""):
    path = state / name
    return path.read_text() if path.exists() else default


def write(name, value):
    (state / name).write_text(value)


def png(width, height):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\x00" + bytes(width * 3) for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def node(text, desc, y):
    return (
        f'<node text="{text}" content-desc="{desc}" resource-id="" class="x" '
        f'clickable="true" bounds="[10,{y}][100,{y + 40}]"/>'
    )


if args[:1] == ["-s"]:
    args = args[2:]
with open(state / "log", "a") as log:
    log.write(" ".join(args) + "\n")
if args[:1] == ["devices"]:
    print("List of devices attached")
    if not (state / "unplugged").exists():
        print(f"{serial}\tdevice")
    sys.exit(0)
if args[:2] == ["mdns", "services"]:
    sys.exit(0)
if (state / "unplugged").exists():
    print(f"adb: device '{serial}' not found", file=sys.stderr)
    sys.exit(1)

command = " ".join(args[1:])
if args[:3] == ["exec-out", "screencap", "-p"]:
    sys.stdout.buffer.write(png(200, 400))
elif args[:3] == ["exec-out", "uiautomator", "dump"]:
    labels = ["Network", "Display", "Sound"] if not read("scrolled") else ["Battery", "Apps", "About"]
    nodes = "".join(node(t, "", 60 + i * 50) for i, t in enumerate(labels))
    nodes += node(read("typed"), "Buscar en Configuración", 10)
    sys.stdout.write(f'<?xml version="1.0"?><hierarchy>{nodes}</hierarchy>')
elif command.startswith("getprop"):
    print(
        {
            "ro.serialno": serial,
            "ro.product.model": "Fake Phone",
            "ro.product.manufacturer": "fake",
            "ro.build.version.release": "14",
            "ro.boot.qemu": "1",
        }.get(args[-1].split()[-1], "")
    )
elif "mWakefulness" in command:
    print("mWakefulness=Awake")
elif "isKeyguardShowing" in command:
    print("isKeyguardShowing=false")
elif command.startswith("dumpsys window displays"):
    print("  Display: mDisplayId=0\n    init=200x400 cur=200x400 app=200x400")
elif command.startswith("pm list packages"):
    print("package:com.android.settings")
elif command.startswith("cmd package resolve-activity"):
    print("priority=0\ncom.android.settings/.Settings")
elif command.startswith("am start"):
    write("front", "com.android.settings")
elif command.startswith("dumpsys activity"):
    print(f"topResumedActivity=ActivityRecord{{1 u0 {read('front', 'com.fake.launcher')}/.Main t1}}")
elif command.startswith("input motionevent"):
    write("scrolled", "1")
elif command.startswith("input text"):
    write("typed", args[-1].split()[-1])
elif command == "input keyevent KEYCODE_HOME":
    write("front", "com.fake.launcher")
