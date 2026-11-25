#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
repo=$PWD
python=$repo/.venv/bin/python
pointer=$repo/.colayout/installation.json

if [[ ! -x "$python" || ! -f "$pointer" ]]; then
    printf '%s\n' 'Run ./setup.sh first.' >&2
    exit 1
fi

case "${1:-status}" in
    start)
        document=$("$python" -c 'from colayout_lite.bootstrap import settings; print(settings()["document"])')
        if [[ ! -f "$document" ]]; then
            printf '%s\n' "Workspace document is missing: $document" >&2
            exit 1
        fi
        mkdir -p artifacts/lite/diagnostics
        exec 9>"$repo/.colayout/app.lock"
        if ! flock -n 9; then
            printf '%s\n' 'CoLayout is already running. Use status to check readiness.'
            exit 0
        fi
        nohup setsid "$python" -X utf8 -m colayout_lite.workspace_app "$document" --agent-api \
            --installation "$pointer" </dev/null >>artifacts/lite/diagnostics/launcher.log 2>&1 &
        printf 'CoLayout started (PID %s). Use status to check readiness.\n' "$!"
        ;;
    status|doctor)
        exec "$python" -X utf8 -m colayout_lite.bootstrap "${1:-status}"
        ;;
    publish)
        exec "$python" -X utf8 -m tools.publish_test_connection --installation "$pointer"
        ;;
    test)
        shift
        exec "$python" -X utf8 -m pytest tests_lite -q "$@"
        ;;
    *)
        printf '%s\n' 'Usage: tools/project.sh {start|status|doctor|publish|test}' >&2
        exit 2
        ;;
esac
