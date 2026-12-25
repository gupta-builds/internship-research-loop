"""Tests for .claude/skills/reviewing-code-changes/scripts/check_conventions.py, run on a scratch repo."""
import pathlib
import subprocess
import sys

import pytest

SCRIPT = (pathlib.Path(__file__).resolve().parents[2]
          / ".claude/skills/reviewing-code-changes/scripts/check_conventions.py")
FLAG = "[FLAG] 1. Zero-LLM in unattended path -- ingestion/source.py"


def report_for(repo, before, after):
    """return the script's report for one staged change to ingestion/source.py."""
    def git(*args):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args],
                       check=True, capture_output=True)
    target = repo / "ingestion/source.py"
    target.parent.mkdir(parents=True)
    git("init", "-q")
    target.write_text(before, encoding="utf-8")
    git("add", "ingestion/source.py")
    git("commit", "-q", "-m", "init")
    target.write_text(after, encoding="utf-8")
    git("add", "ingestion/source.py")
    r = subprocess.run([sys.executable, str(SCRIPT), "--cached"], cwd=repo, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


@pytest.mark.parametrize("line", [
    "import openai",
    "import anthropic",
    "from openai import OpenAI",
    "from anthropic.types import Message",
])
def test_an_added_model_import_is_flagged(tmp_path, line):
    """each way of importing a model SDK into the unattended path is reported."""
    assert FLAG in report_for(tmp_path, "x = 1\n", f"x = 1\n{line}\n")


@pytest.mark.parametrize("before, after", [
    ("import openai\nx = 1\n", "x = 1\n"),             # the line is removed
    ("import openai\nx = 1\n", "import openai\nx = 2\n"),  # the line is unchanged context
])
def test_only_added_lines_are_scanned(tmp_path, before, after):
    """removing or keeping an import is not adding one."""
    assert "No mechanical findings" in report_for(tmp_path, before, after)
