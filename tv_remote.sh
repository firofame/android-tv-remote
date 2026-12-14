#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if command -v uv >/dev/null 2>&1; then
  exec uv run --project "$SCRIPT_DIR" python "$SCRIPT_DIR/tv_remote.py" "${@:-interactive}"
fi
exec python3 "$SCRIPT_DIR/tv_remote.py" "${@:-interactive}"
