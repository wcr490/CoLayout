#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

uv_bin=$(command -v uv || true)
uv_bin=${uv_bin:-"$HOME/.local/bin/uv"}
if [[ ! -x "$uv_bin" ]]; then
    printf '%s\n' 'Install uv from https://docs.astral.sh/uv/getting-started/installation/ first.' >&2
    exit 1
fi
command -v git >/dev/null
python=.venv/bin/python
if [[ ! -x "$python" ]]; then
    "$uv_bin" venv --python 3.13 .venv
fi
"$python" -c 'import sys; assert sys.version_info[:2] == (3, 13), "Use Python 3.13"'
"$python" tools/bootstrap_bridge.py "$@"
"$uv_bin" pip install --python "$python" -r requirements-locked.txt
"$uv_bin" pip install --python "$python" --no-deps .colayout/dependencies/virtuoso-bridge
"$uv_bin" pip install --python "$python" --no-deps -e .
"$python" -X utf8 -m colayout_lite.bootstrap init
"$python" -X utf8 tools/check_environment.py
