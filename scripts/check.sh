#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export PHONE_HARNESS_TELEMETRY=0 PHONE_HARNESS_NO_UPDATE_CHECK=1
new="scripts/android_smoke.py tests/test_android_control.py tests/support/fake_adb.py"
uvx ruff@0.14.0 format --config scripts/ruff.toml --check $new
uvx ruff@0.14.0 check --config scripts/ruff.toml --select E4,E7,E9,F --ignore E402 $new
uvx ruff@0.14.0 check --config scripts/ruff.toml --select E9,F src/phone_harness/android.py
tests="tests"
if [ "${1:-}" = "--quick" ]; then
  tests="tests/test_android_control.py tests/test_android.py tests/test_android_screen_bounds.py tests/test_backend_contract.py tests/test_cli.py"
fi
uv run --quiet --with pytest --with pip python -m pytest -q -p no:cacheprovider $tests
