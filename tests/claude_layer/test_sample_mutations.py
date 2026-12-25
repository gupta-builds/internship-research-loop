"""Tests for scripts/sample_mutations.py, on a scratch repo with one synthetic hook."""
import pathlib
import subprocess
import sys

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "scripts/sample_mutations.py"
HOOK = ".claude/hooks/limit.py"
SOURCE = '''# a comment with == and "and" in it must never be mutated
def over(n):
    """n > 10 in a docstring is not code."""
    return n > 10
'''
STRONG = "assert not limit.over(10) and limit.over(11)"
WEAK = "assert limit.over(99)"                          # never looks at the boundary


def make_repo(root, assertion):
    """write the hook and one test that names it."""
    (root / ".claude/hooks").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / HOOK).write_text(SOURCE, encoding="utf-8")
    (root / "tests/test_limit.py").write_text(
        "import importlib.util\n"
        f"spec = importlib.util.spec_from_file_location('limit', {str(root / HOOK)!r})  # limit.py\n"
        "limit = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(limit)\n\n\n"
        f"def test_limit():\n    {assertion}\n", encoding="utf-8")


def run(root, *args):
    """return (exit code, stdout, stderr) of the sampler."""
    r = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


@pytest.mark.parametrize("assertion, survived", [(STRONG, 0), (WEAK, 1)])
def test_a_flip_survives_only_when_no_test_notices(tmp_path, assertion, survived):
    """the report names the line of a surviving flip, restores the file and exits 0 either way."""
    make_repo(tmp_path, assertion)
    code, out, err = run(tmp_path, HOOK)
    assert code == 0, err
    assert f"{survived} of 1 sampled mutation(s) survived" in out       # the only flip is the real `>`
    assert (f"survivor: {HOOK}:4 `>` to `>=`" in out) is bool(survived)
    assert (tmp_path / HOOK).read_text(encoding="utf-8") == SOURCE


def test_only_scripts_changed_since_the_base_are_sampled(tmp_path):
    """a changed test file or document is not sampled."""
    make_repo(tmp_path, STRONG)

    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                        *args], check=True, capture_output=True)

    git("init", "-q", "-b", "master")
    git("add", "tests/test_limit.py")
    git("commit", "-q", "-m", "base")
    git("switch", "-q", "-c", "chore/x")
    (tmp_path / "notes.md").write_text("x\n", encoding="utf-8")
    git("add", HOOK, "notes.md")
    git("commit", "-q", "-m", "add the hook")
    code, out, err = run(tmp_path, "--base", "master")
    assert code == 0, err
    assert "in 1 changed script(s)" in out


def test_an_unknown_base_is_validator_not_run(tmp_path):
    make_repo(tmp_path, STRONG)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    code, _, err = run(tmp_path, "--base", "no-such-ref")
    assert code == 2 and err.startswith("VALIDATOR NOT RUN")
