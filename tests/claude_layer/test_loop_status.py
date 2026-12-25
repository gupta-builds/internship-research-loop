"""Tests for .claude/skills/verifying-the-loop/scripts/loop_status.py.
The repo root, the vault and every gh and pytest result here are synthetic; no test calls GitHub."""
import importlib.util
import json
import pathlib
import subprocess
import sys

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / ".claude/skills/verifying-the-loop/scripts/loop_status.py"
DOSSIERS = "10_Areas/Career/Internships/List/Dossiers"


def load():
    """return the script as a module."""
    spec = importlib.util.spec_from_file_location("loop_status", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def world(tmp_path, monkeypatch):
    """a synthetic repo root and vault with two dossiers, both in the manifest."""
    root, vault = tmp_path / "repo", tmp_path / "vault"
    (root / "logs").mkdir(parents=True)
    (root / "state").mkdir()
    (root / "run_pipeline.py").write_text("# synthetic\n", encoding="utf-8")
    record = {"timestamp": "2026-11-28T00:00:00+00:00", "dossier_total": 2, "written_count": 1, "halted": False}
    (root / "logs/runs.jsonl").write_text(json.dumps({"dossier_total": 9}) + "\n" + json.dumps(record) + "\n",
                                          encoding="utf-8")
    paths = [f"{DOSSIERS}/1 - AI & ML/Example A.md", f"{DOSSIERS}/Other/Example B.md"]
    for rel in paths:
        (vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (vault / rel).write_text("synthetic\n", encoding="utf-8")
    (vault / DOSSIERS / "Viewed").mkdir()
    (vault / DOSSIERS / "Viewed" / "Old.md").write_text("synthetic\n", encoding="utf-8")   # not counted
    (root / "state/dossier_uids.json").write_text(json.dumps({p: f"uid-{i}" for i, p in enumerate(paths)}),
                                                  encoding="utf-8")
    (root / "state/seen_ids.json").write_text(json.dumps(["uid-0", "uid-1", "uid-gone"]), encoding="utf-8")
    monkeypatch.setenv("JARVIS_DIR", str(vault))
    return root, vault


def fake_run(issues=(), runs=None, gh_code=0):
    """return a run_cmd stand-in: pytest passes, gh returns the given runs and issues."""
    runs = runs if runs is not None else [{"databaseId": 1, "status": "completed", "conclusion": "success"}]

    def run_cmd(cmd, cwd, timeout=120):
        """answer one command with synthetic output."""
        if cmd[:3] == [sys.executable, "-m", "pytest"]:
            return 0, "....\n4 passed in 0.10s\n", ""
        if cmd[:3] == ["gh", "run", "list"]:
            return gh_code, json.dumps(runs), "synthetic gh error" if gh_code else ""
        if cmd[:3] == ["gh", "issue", "list"]:
            return gh_code, json.dumps(list(issues)), "synthetic gh error" if gh_code else ""
        raise AssertionError(f"unexpected command {cmd}")
    return run_cmd


def run(world, monkeypatch, capsys, *args, **fake):
    """return (exit code, stdout) of the script on the synthetic world."""
    m = load()
    monkeypatch.setattr(m, "run_cmd", fake_run(**fake))
    code = m.main(["--root", str(world[0]), *args])
    return code, capsys.readouterr().out


def test_healthy_world_flags_nothing(world, monkeypatch, capsys):
    """healthy world flags nothing."""
    code, out = run(world, monkeypatch, capsys,
                    issues=[{"number": 5, "title": "Write-gate rejected 1 item(s) on required_fields at x"}])
    assert code == 0 and out.splitlines()[-1] == "flagged: none"
    assert "pytest exit 0: 4 passed in 0.10s" in out
    assert "run.yml: 1 runs: 1 success" in out
    assert "2 dossier(s); match: yes" in out and "dossier_total 2" in out
    assert "seen_ids: 3; manifest entries: 2" in out
    assert "#5 Write-gate rejected" in out and "systemic write-gate rejection" in out


def test_failed_run_is_flagged_with_its_id(world, monkeypatch, capsys):
    """failed run is flagged with its id."""
    runs = [{"databaseId": 7, "status": "completed", "conclusion": "failure"},
            {"databaseId": 8, "status": "completed", "conclusion": "success"}]
    code, out = run(world, monkeypatch, capsys, runs=runs)
    assert code == 1 and "failed: 7" in out and "flagged: Workflows" in out


def test_count_mismatch_is_flagged(world, monkeypatch, capsys):
    """count mismatch is flagged."""
    (world[1] / DOSSIERS / "Other" / "Extra.md").write_text("synthetic\n", encoding="utf-8")
    code, out = run(world, monkeypatch, capsys)
    assert code == 1 and "3 dossier(s); match: no" in out
    assert "vault dossiers not in the manifest: 1" in out
    assert out.splitlines()[-1] == "flagged: Dossier counts, Manifest and seen_ids"    # each section flags itself


def test_manifest_path_missing_in_the_vault_is_flagged(world, monkeypatch, capsys):
    """manifest path missing in the vault is flagged."""
    (world[1] / DOSSIERS / "Other" / "Example B.md").unlink()
    code, out = run(world, monkeypatch, capsys)
    assert code == 1 and "manifest paths missing in the vault: 1" in out


def test_unmapped_issue_is_flagged(world, monkeypatch, capsys):
    """unmapped issue is flagged."""
    code, out = run(world, monkeypatch, capsys, issues=[{"number": 9, "title": "Something a person filed"}])
    assert code == 1 and "#9 Something a person filed -> UNMAPPED" in out


@pytest.mark.parametrize("title, trigger", [
    ("Run halted (KeyError) at 2026-11-28", "schema drift or fetch halt"),
    ("simplify: filter_match_count stuck at 0 for 3 consecutive runs (x)", "zero-match streak"),
    ("Recheck halted: mass-move brake at 2026", "mass-move brake"),
    ("Revalidate: 2 live dossier(s) now fail current rules (2026-11-28)", "revalidate.py: regressions"),
    ("3 new dossier(s) ready for /promote", "run.yml: dossier-ready notice"),
])
def test_each_trigger_title_maps(world, monkeypatch, capsys, title, trigger):
    """each trigger title maps."""
    code, out = run(world, monkeypatch, capsys, issues=[{"number": 1, "title": title}])
    assert code == 0 and trigger in out


def test_gh_failure_is_not_run_not_silence(world, monkeypatch, capsys):
    """gh failure is not run, not silence."""
    code, out = run(world, monkeypatch, capsys, gh_code=4)
    assert code == 1 and "run.yml: NOT RUN: gh exited 4" in out and "## 5. Open issues\nNOT RUN" in out


def test_unset_vault_is_not_run(world, monkeypatch, capsys):
    """unset vault is not run."""
    monkeypatch.delenv("JARVIS_DIR")
    code, out = run(world, monkeypatch, capsys)
    assert code == 1 and "vault: NOT RUN: JARVIS_DIR is not set" in out


def test_skip_tests_is_reported(world, monkeypatch, capsys):
    """skip tests is reported."""
    code, out = run(world, monkeypatch, capsys, "--skip-tests")
    assert code == 1 and "NOT RUN: --skip-tests was given" in out


@pytest.mark.parametrize("present", [(), ("run_pipeline.py",), ("logs",)])
def test_wrong_root_is_validator_not_run(tmp_path, present):
    """a folder missing either marker is not the repo."""
    for name in present:
        (tmp_path / name).mkdir() if name == "logs" else (tmp_path / name).write_text("# synthetic\n")
    r = subprocess.run([sys.executable, str(SCRIPT), "--root", str(tmp_path), "--skip-tests"],
                       capture_output=True, text=True)
    assert r.returncode == 2 and r.stderr.startswith("VALIDATOR NOT RUN")
