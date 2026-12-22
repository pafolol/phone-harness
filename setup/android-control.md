# Android control from the Mac

Needs `adb` (Android platform-tools), `scrcpy` (`brew install scrcpy`) and `uv`. Connect the phone as in
[android.md](android.md). Run `./phone-harness` from the checkout; it keeps telemetry off unless
`PHONE_HARNESS_TELEMETRY=1`.

| Task | Command |
|---|---|
| Devices and status | `./phone-harness android devices [--json]` |
| Choose a phone | `./phone-harness android use NAME`, or `ANDROID_SERIAL=ID` |
| See and control it | `./phone-harness android mirror` |
| Diagnose | `./phone-harness doctor android` |
| Verify on hardware | `scripts/android_smoke.py` (writes `evidence/<time>/report.json`) |

From a script or an agent, the same calls work on every backend:

```sh
PHONE_HARNESS_PLATFORM=android ./phone-harness <<'PY'
open_app("com.android.settings")
screenshot()
print(ui()[:5])
scroll("down")
tap(500, 500)
type_text("hello")
back()
home()
PY
```

A disconnect raises `DeviceDisconnected`; the next call reconnects. `adb` cannot type non-ASCII text,
so those calls raise `Unsupported`; paste in the mirror window instead.
