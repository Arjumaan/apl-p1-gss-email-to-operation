#!/bin/sh
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -n "${PYTHON:-}" ]; then
  exec "$PYTHON" "$script_dir/llm_health.py" "$@"
elif [ -x "$script_dir/../.venv/bin/python" ]; then
  exec "$script_dir/../.venv/bin/python" "$script_dir/llm_health.py" "$@"
elif [ -x "$script_dir/../.venv/Scripts/python.exe" ]; then
  exec "$script_dir/../.venv/Scripts/python.exe" "$script_dir/llm_health.py" "$@"
elif command -v python3 >/dev/null 2>&1; then
  exec python3 "$script_dir/llm_health.py" "$@"
else
  exec python "$script_dir/llm_health.py" "$@"
fi
