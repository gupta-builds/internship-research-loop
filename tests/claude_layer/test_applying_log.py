"""Tests for .claude/skills/prepare-application/scripts/applying_log.py.
Every Applying note here is synthetic and built in tmp_path; none is a real application."""
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".claude/skills/prepare-application/scripts/applying_log.py"
NOTE = """---
type: project
project_kind: project
stage: Preparing
---
# Example Role - Example Co

## Goal
Synthetic note for a test.

## Log
- **2026-11-20:** Created note (synthetic).
{lines}
## Rules
none
"""                                                                # synthetic, the Applying Standard's shape


def note(tmp_path, *lines):
    """write a synthetic Applying note holding the given Log lines and return its path."""
    path = tmp_path / "Example Role - Example Co.md"
    path.write_text(NOTE.format(lines="".join(f"{line}\n" for line in lines)), encoding="utf-8")
    return path


def run(*args):
    """return (exit code, stdout, stderr) of the script."""
    r = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


#### --format prints one line in the Standard's shape

def test_format_prints_a_dated_step_line():
    """format prints a dated step line."""
    code, out, _ = run("--format", "prepare-application", "draft", "done", "evidence exit 0, humanizer exit 0",
                       "--date", "2026-11-28")
    assert code == 0
    assert out == "- **2026-11-28:** /prepare-application draft done: evidence exit 0, humanizer exit 0\n"


@pytest.mark.parametrize("args", [
    ("--format", "prepare-application", "dance", "done", "x"),          # not a step
    ("--format", "prepare-application", "draft", "maybe", "x"),         # not a status
    ("--format", "promote", "draft", "done", "x"),                      # not one of the two commands
    ("--format", "prepare-application", "draft", "done", "two\nlines"), # a Log entry is one line
    ("--format", "prepare-application", "draft", "done", "   "),
    ("--format", "prepare-application", "draft", "done", "x", "--date", "tomorrow"),   # review finding: the reader rejects it
    ("--format", "prepare-application", "draft", "done", "x", "--date", "20261128"),   # ISO, but not the Log's shape
    ("--format", "prepare-application", "draft", "done", "x", "--date", "2026-02-30"),
])
def test_format_refuses_a_bad_line(args):
    """format refuses a bad line."""
    code, _, err = run(*args)
    assert code == 2 and err.startswith("VALIDATOR NOT RUN")


#### reading a note's Log

def test_empty_log_starts_at_gates(tmp_path):
    """empty log starts at gates."""
    code, out, _ = run(note(tmp_path))
    assert code == 0 and out.splitlines()[-1] == "next: gates"


def test_resume_starts_at_the_first_step_not_done(tmp_path):
    """resume starts at the first step not done."""
    path = note(tmp_path,
                "- **2026-11-28:** /prepare-application gates done: ready, tier 1",
                "- **2026-11-28:** /prepare-application draft done: 2 gaps",
                "- **2026-11-28:** /prepare-application review waiting: round 1 REVISE")
    code, out, _ = run(path)
    assert code == 0 and out.splitlines()[-1] == "next: review"


def test_latest_line_for_a_step_wins(tmp_path):
    """latest line for a step wins."""
    path = note(tmp_path,
                "- **2026-11-28:** /prepare-application gates done: ready",
                "- **2026-11-28:** /prepare-application draft done: 0 gaps",
                "- **2026-11-28:** /prepare-application review waiting: round 1 REVISE",
                "- **2026-11-28:** /prepare-application review done: round 2 PASS",
                "- **2026-11-28:** /prepare-application approval waiting: table shown")
    assert run(path)[1].splitlines()[-1] == "next: approval"


def test_daily_batch_lines_count_too(tmp_path):
    """daily batch lines count too."""
    path = note(tmp_path, "- **2026-11-28:** /daily-batch gates done: ready")
    assert run(path)[1].splitlines()[-1] == "next: draft"


def test_every_step_done_says_so(tmp_path):
    """every step done says so."""
    steps = ("gates", "draft", "review", "approval", "documents", "link")
    path = note(tmp_path, *(f"- **2026-11-28:** /prepare-application {s} done: ok" for s in steps))
    assert run(path)[1].splitlines()[-1] == "next: none (every step has a done line)"


def test_undated_log_line_fails(tmp_path):
    """undated log line fails."""
    code, out, _ = run(note(tmp_path, "- drafted the letter"))
    assert code == 1 and "[log] line 13: not a dated entry" in out


def test_malformed_step_line_fails(tmp_path):
    """malformed step line fails."""
    code, out, _ = run(note(tmp_path, "- **2026-11-28:** /prepare-application drafting done: x"))
    assert code == 1 and "not a step line" in out


#### could not run

def test_missing_note_is_validator_not_run(tmp_path):
    """missing note is validator not run."""
    code, _, err = run(tmp_path / "nope.md")
    assert code == 2 and err.startswith("VALIDATOR NOT RUN")


def test_note_without_a_log_heading_is_validator_not_run(tmp_path):
    """note without a log heading is validator not run."""
    path = tmp_path / "x.md"
    path.write_text("---\ntype: project\n---\n# X\n\n## Goal\nsynthetic\n", encoding="utf-8")
    code, _, err = run(path)
    assert code == 2 and "no '## Log' heading" in err


@pytest.mark.parametrize("detail, code", [("round 1 PASS", 0), ("PASS", 2), ("round 3 PASS", 2), ("round 12 PASS", 2)])
def test_a_review_line_names_its_round(detail, code):
    r = subprocess.run([sys.executable, str(SCRIPT), "--format", "daily-batch", "review", "done", detail],
                       capture_output=True, text=True)
    assert r.returncode == code, r.stdout + r.stderr
