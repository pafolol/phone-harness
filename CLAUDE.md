Fork of phone-harness/phone-harness. Android work lives on `android-device-control`.

- Check: `scripts/check.sh` (hooks: `git config core.hooksPath .githooks`).
- Phone test: `scripts/android_smoke.py`; only its report counts as hardware evidence.
- No new code comments. Keep upstream files' style; add, do not reformat.
- Ask before changing phone security settings or doing anything destructive.
