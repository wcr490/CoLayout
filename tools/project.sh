#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
repo=$PWD
python=$repo/.venv/bin/python
pointer=$repo/.colayout/installation.json
action=${1:-start}

if [[ ! -x "$python" || ! -f "$pointer" ]]; then
    printf '%s\n' 'Run ./setup.sh first.' >&2
    exit 1
fi

wait_ready() {
    local app_pid=${1:-} deadline=$((SECONDS + 30))
    while (( SECONDS < deadline )); do
        if "$python" -X utf8 -m colayout_lite.bootstrap status >/dev/null 2>&1; then
            return 0
        fi
        if [[ -n "$app_pid" ]] && ! kill -0 "$app_pid" 2>/dev/null; then
            return 1
        fi
        sleep 0.25
    done
    return 1
}

case "$action" in
    start)
        document=$("$python" -c 'from colayout_lite.bootstrap import settings; print(settings()["document"])')
        if [[ ! -f "$document" ]]; then
            printf '%s\n' "Workspace document is missing: $document" >&2
            exit 1
        fi
        mkdir -p artifacts/lite/diagnostics
        exec 9>"$repo/.colayout/app.lock"
        if ! flock -n 9; then
            if wait_ready; then
                printf '%s\n' 'CoLayout is already running.'
                exit 0
            fi
            printf '%s\n' 'An existing CoLayout launcher holds the lock but the APP is not ready. Check artifacts/lite/diagnostics/launcher.log.' >&2
            exit 1
        fi
        if "$python" -X utf8 -m colayout_lite.bootstrap status >/dev/null 2>&1; then
            printf '%s\n' 'CoLayout is already running.'
            exit 0
        fi
        # Qt's native Wayland grabbing popups can disappear immediately.
        # Use XWayland on GNOME/Wayland desktops when it is available, while
        # honoring any explicit platform selection by the user.
        if [[ -z "${QT_QPA_PLATFORM:-}" && -n "${WAYLAND_DISPLAY:-}" && -n "${DISPLAY:-}" ]]; then
            export QT_QPA_PLATFORM=xcb
        fi
        launcher=(nohup setsid --wait)
        # A desktop session's transient user scope survives the launching terminal.
        if command -v systemd-run >/dev/null && command -v systemctl >/dev/null &&
            systemctl --user show-environment >/dev/null 2>&1; then
            launcher+=(systemd-run --user --scope --quiet)
        fi
        "${launcher[@]}" "$python" -X utf8 -m colayout_lite.workspace_app "$document" --agent-api \
            --installation "$pointer" </dev/null >>artifacts/lite/diagnostics/launcher.log 2>&1 &
        app_pid=$!
        if wait_ready "$app_pid"; then
            printf 'CoLayout started and ready (launcher PID %s).\n' "$app_pid"
        else
            printf '%s\n' 'CoLayout did not become ready. Check artifacts/lite/diagnostics/launcher.log.' >&2
            exit 1
        fi
        ;;
    status|doctor)
        exec "$python" -X utf8 -m colayout_lite.bootstrap "$action"
        ;;
    publish)
        exec "$python" -X utf8 -m tools.publish_test_connection --installation "$pointer"
        ;;
    test)
        shift
        exec "$python" -X utf8 -m pytest tests_lite -q "$@"
        ;;
    *)
        printf '%s\n' 'Usage: tools/project.sh [start|status|doctor|publish|test]' >&2
        exit 2
        ;;
esac
