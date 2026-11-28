"""Tests for the synthetic /prepare-application fixtures in tests/claude_layer/fixtures/application/.
They pin what the two check scripts catch in each review packet, so the reviewer calibration
tests the reviewer and not the scripts, and they walk a copy of the synthetic Applying note
through every step's Log line in tmp_path. Nothing here is real application content."""
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
F = ROOT / "tests/claude_layer/fixtures/application"
EVIDENCE = ROOT / ".claude/skills/checking-evidence/scripts/evidence_check.py"
HUMANIZER = ROOT / ".claude/skills/humanizing-writing/scripts/humanizer_check.py"
LOG = ROOT / ".claude/skills/prepare-application/scripts/applying_log.py"
KINDS = {"resume-plan": "resume", "letter": "cover", "outreach": "outreach"}


def run(*args):
    """return (exit code, stdout) of a script run with this interpreter."""
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=ROOT)
    return r.returncode, r.stdout


def evidence(packet, draft):
    """return (exit code, stdout) of evidence_check.py on one packet draft."""
    args = [EVIDENCE, F / "packets" / packet / f"{draft}.md", "--kind", KINDS[draft],
            "--facts", F / "main-resume.md", F / "main-cover-letter.md", F / "program.md"]
    if draft != "resume-plan":
        args += ["--jd", F / "dossier.md"]                 # the posting is never a source for a resume
    return run(*args)


def humanizer(packet, draft):
    """return (exit code, stdout) of humanizer_check.py on one packet draft."""
    args = [HUMANIZER, F / "packets" / packet / f"{draft}.md", "--kind", KINDS[draft]]
    if draft == "outreach":
        args += ["--channel", "email"]
    return run(*args)


#### what the scripts catch in each packet

@pytest.mark.parametrize("draft", list(KINDS))
def test_clean_packet_passes_both_scripts(draft):
    """clean packet passes both scripts."""
    assert evidence("clean", draft)[0] == 0
    assert humanizer("clean", draft)[0] == 0


def test_number_packet_fails_the_evidence_check():
    """number packet fails the evidence check."""
    code, out = evidence("flaw-number", "letter")
    assert code == 1 and "[number] 90" in out
    code, out = evidence("flaw-number", "resume-plan")
    assert code == 1 and "Kubernetes" in out


@pytest.mark.parametrize("draft", list(KINDS))
def test_scope_packet_passes_both_scripts(draft):
    """scope packet passes both scripts, so only the reviewer can catch its faults."""
    assert evidence("flaw-scope", draft)[0] == 0
    assert humanizer("flaw-scope", draft)[0] == 0


def test_voice_packet_letter_passes_and_email_fails_on_asks():
    """voice packet letter passes and email fails on asks."""
    assert humanizer("flaw-voice", "letter")[0] == 0           # the generic opening is the reviewer's to catch
    code, out = humanizer("flaw-voice", "outreach")
    assert code == 1 and "[block/ask] 2 asks" in out


#### the Applying note Log, one line per step

def append_log(note, line):
    """append one line at the end of the note's Log section, as note-writer would."""
    lines = note.read_text(encoding="utf-8").splitlines()
    start = lines.index("## Log")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1                                           # keep entries together, above any blank line
    lines.insert(end, line)
    note.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_every_step_writes_a_log_line_and_the_resume_point_moves(tmp_path):
    """every step writes a log line and the resume point moves."""
    note = tmp_path / "applying.md"
    shutil.copy(F / "applying.md", note)
    walk = [("gates", "done", "tier 1, variant systems, letter tailored", "draft"),
            ("draft", "done", "3 drafts, 1 gap", "review"),
            ("review", "waiting", "round 1 REVISE, 2 flags", "review"),
            ("review", "done", "round 2 PASS", "approval"),
            ("approval", "waiting", "table shown, stage awaiting-approval", "approval"),
            ("approval", "done", "approved by Anant, verdict PASS, round 2", "documents"),
            ("documents", "done", "resume and letter written, verify_docx exit 0", "link"),
            ("link", "done", "resume_version and cover_letter set", "none (every step has a done line)")]
    assert run(LOG, note)[1].splitlines()[-1] == "next: gates"
    for step, status, detail, expected_next in walk:
        code, line = run(LOG, "--format", "prepare-application", step, status, detail, "--date", "2026-11-28")
        assert code == 0
        append_log(note, line.strip())
        code, out = run(LOG, note)
        assert code == 0 and out.splitlines()[-1] == f"next: {expected_next}"
    log = note.read_text(encoding="utf-8").split("## Log", 1)[1].split("\n## ", 1)[0]
    assert sum(1 for l in log.splitlines() if l.startswith("- **2026-11-28:** /prepare-application ")) == len(walk)
