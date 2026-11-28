"""Tests for scripts/check_mutations.py. Each repo here is a synthetic two-file project in tmp_path."""
import importlib.util
import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/check_mutations.py"
CALC = "def add(a, b):\n    return a + b\n\n\ndef label(x):\n    return 'big' if x > 9 else 'small'\n"
TEST = "from calc import add, label\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"   # label() is never tested


def repo(tmp_path, entries):
    """write the synthetic project and its mutation list; return the root."""
    (tmp_path / "calc.py").write_text(CALC, encoding="utf-8")
    (tmp_path / "test_calc.py").write_text(TEST, encoding="utf-8")
    (tmp_path / "mutations.json").write_text(json.dumps(entries), encoding="utf-8")
    return tmp_path


def entry(id_, old, new, test="test_calc.py::test_add"):
    """return one mutation entry for calc.py."""
    return {"id": id_, "file": "calc.py", "old": old, "new": new, "test": test}


def run(root, *extra):
    """return (exit code, stdout, stderr) of the runner on a synthetic root."""
    r = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), "--mutations", str(root / "mutations.json"),
                        *extra], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def test_caught_mutation_passes_and_restores_the_file(tmp_path):
    """caught mutation passes and restores the file."""
    root = repo(tmp_path, [entry("M1", "return a + b", "return a - b")])
    code, out, _ = run(root)
    assert code == 0 and "| caught |" in out and "1 of 1 caught" in out
    assert (root / "calc.py").read_text(encoding="utf-8") == CALC


def test_surviving_mutation_fails(tmp_path):
    """surviving mutation fails."""
    root = repo(tmp_path, [entry("M1", "return a + b", "return a - b"), entry("M2", "x > 9", "x > 99")])
    code, out, _ = run(root)
    assert code == 1 and "| M2 |" in out and "| survived |" in out and "1 of 2 caught" in out
    assert (root / "calc.py").read_text(encoding="utf-8") == CALC


@pytest.mark.parametrize("old", ["return a * b", "return"])     # missing, and more than once
def test_stale_anchor_fails(tmp_path, old):
    """stale anchor fails."""
    code, out, _ = run(repo(tmp_path, [entry("M1", old, "pass")]))
    assert code == 1 and "| stale |" in out


def test_test_that_fails_after_restore_fails(tmp_path):
    """test that fails after restore fails."""
    root = repo(tmp_path, [entry("M1", "return a + b", "return a - b", test="test_calc.py::test_missing")])
    code, out, _ = run(root)
    assert code == 1 and "red-after-restore" in out


def test_list_runs_nothing(tmp_path):
    """list runs nothing."""
    root = repo(tmp_path, [entry("M1", "return a + b", "return a - b")])
    code, out, _ = run(root, "--list")
    assert code == 0 and out.splitlines()[-1] == "1 mutation(s) listed" and "caught" not in out


def test_only_selects_ids(tmp_path):
    """only selects ids."""
    root = repo(tmp_path, [entry("M1", "return a + b", "return a - b"), entry("M2", "x > 9", "x > 99")])
    code, out, _ = run(root, "--only", "M1")
    assert code == 0 and "M2" not in out


@pytest.mark.parametrize("bad", ["not json", "[]", '[{"id": "M1"}]',
                                 '[{"id": "M1", "file": "a", "old": "b", "new": "c", "test": "d"},'
                                 ' {"id": "M1", "file": "a", "old": "b", "new": "c", "test": "d"}]'])
def test_bad_list_is_validator_not_run(tmp_path, bad):
    """bad list is validator not run."""
    root = repo(tmp_path, [])
    (root / "mutations.json").write_text(bad, encoding="utf-8")
    code, _, err = run(root)
    assert code == 2 and err.startswith("VALIDATOR NOT RUN")


def test_unknown_only_id_is_validator_not_run(tmp_path):
    """unknown only id is validator not run."""
    code, _, err = run(repo(tmp_path, [entry("M1", "return a + b", "return a - b")]), "--only", "M9")
    assert code == 2 and "M9" in err


def test_file_is_restored_when_the_test_run_raises(tmp_path, monkeypatch):
    """file is restored when the test run raises."""
    spec = importlib.util.spec_from_file_location("check_mutations", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    root = repo(tmp_path, [])

    def boom(root, node):
        """raise as a crashed pytest run would."""
        raise OSError("synthetic crash")
    monkeypatch.setattr(m, "pytest", boom)
    with pytest.raises(OSError):
        m.run_one(root, entry("M1", "return a + b", "return a - b"))
    assert (root / "calc.py").read_text(encoding="utf-8") == CALC


def test_repo_list_is_well_formed():
    """repo list is well formed."""
    code, out, err = run_repo_list()
    assert code == 0, err
    assert int(out.splitlines()[-1].split()[0]) >= 1


def run_repo_list():
    """return (exit code, stdout, stderr) of --list on the repo's own mutation list."""
    r = subprocess.run([sys.executable, str(SCRIPT), "--list"], capture_output=True, text=True, cwd=ROOT)
    return r.returncode, r.stdout, r.stderr
