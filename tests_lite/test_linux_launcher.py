import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest


@pytest.fixture
def installation(tmp_path):
    if sys.platform != 'linux' or any(not shutil.which(tool) for tool in ('bash', 'flock', 'setsid')):
        pytest.skip('Linux shell launcher requires bash, flock and setsid')
    root = tmp_path / 'Test installation'
    root.mkdir()
    for folder in ('tools', '.colayout', '.venv/bin', 'fake-bin'):
        (root / folder).mkdir(parents=True)
    script = root / 'tools/project.sh'
    shutil.copy2(Path(__file__).resolve().parents[1] / 'tools/project.sh', script)
    (root / '.colayout/installation.json').write_text('{}')
    (root / 'document.json').write_text('{}')
    # Keep the fake APP inside the test's process tree instead of the desktop's
    # user systemd scope. The live launcher is also verified separately.
    systemctl = root / 'fake-bin/systemctl'
    systemctl.write_text('#!/bin/sh\nexit 1\n')
    systemctl.chmod(0o755)
    fake_python = root / '.venv/bin/python'
    fake_python.write_text('''#!/usr/bin/env bash
set -eu
root=$COLAYOUT_TEST_INSTALLATION
if [[ "$1" == -c ]]; then
    printf '%s\\n' "$root/document.json"
elif [[ "$4" == colayout_lite.bootstrap && "$5" == status ]]; then
    [[ -f "$root/ready" ]] || exit 1
    printf '%s\\n' '{"state":"clean"}'
elif [[ "$4" == colayout_lite.workspace_app ]]; then
    printf '%s\\n' "$$" >> "$root/launches"
    printf '%s\\n' "${QT_QPA_PLATFORM:-}" > "$root/platform"
    [[ "${COLAYOUT_TEST_FAIL:-0}" != 1 ]] || exit 7
    sleep 0.35
    touch "$root/ready"
    while [[ ! -e "$root/stop" ]]; do sleep 0.05; done
    rm "$root/ready"
else
    exit 2
fi
''')
    fake_python.chmod(0o755)
    env = dict(os.environ, COLAYOUT_TEST_INSTALLATION=str(root),
               PATH=str(root / 'fake-bin') + os.pathsep + os.environ['PATH'])
    try:
        yield root, script, env
    finally:
        (root / 'stop').touch()
        deadline = time.monotonic() + 3
        while (root / 'ready').exists() and time.monotonic() < deadline:
            time.sleep(.05)


def test_launcher_defaults_to_start_and_waits_for_readiness(installation):
    root, script, env = installation
    def run(*args):
        return subprocess.run([str(script), *args], env=env, capture_output=True, text=True, timeout=10)

    assert run('status').returncode != 0
    started = run()
    assert started.returncode == 0 and 'started and ready' in started.stdout
    assert run('status').stdout.strip() == '{"state":"clean"}'
    repeated = run('start')
    assert repeated.returncode == 0 and 'already running' in repeated.stdout
    assert len((root / 'launches').read_text().splitlines()) == 1


def test_launcher_reports_early_exit_instead_of_success(installation):
    _, script, env = installation
    failed = subprocess.run([str(script)], env=dict(env, COLAYOUT_TEST_FAIL='1'),
                            capture_output=True, text=True, timeout=10)
    assert failed.returncode != 0
    assert 'did not become ready' in failed.stderr


@pytest.mark.parametrize('explicit,expected', [('', 'xcb'), ('wayland', 'wayland')])
def test_launcher_uses_xwayland_for_menus_but_respects_explicit_backend(installation, explicit, expected):
    root, script, env = installation
    env.update(DISPLAY=':1', WAYLAND_DISPLAY='wayland-test', QT_QPA_PLATFORM=explicit)
    started = subprocess.run([str(script)], env=env, capture_output=True, text=True, timeout=10)
    assert started.returncode == 0
    assert (root / 'platform').read_text().strip() == expected
