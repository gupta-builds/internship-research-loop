"""The contract every PreToolUse and Stop hook shares for input it cannot read."""
import os
import pathlib
import subprocess
import sys

import pytest

HOOKS = pathlib.Path(__file__).resolve().parents[2] / ".claude/hooks"


@pytest.mark.parametrize("hook", ["bash_guard.py", "protect_files.py", "verdict_check.py"])
def test_unreadable_payload_passes_with_warning(hook):
    """a payload that is not JSON must not block the call, and must say it was not read."""
    env = {k: v for k, v in os.environ.items() if k != "RULES_UNLOCK"}   # protect_files exits early when set
    r = subprocess.run([sys.executable, str(HOOKS / hook)], input="{bad", capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "unreadable payload" in r.stderr
