"""Tests for start_phase.sh and finish_phase.sh. Every repo here is a synthetic origin and clone in tmp_path."""
import os
import pathlib
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
START = ROOT / ".claude/skills/start-phase/scripts/start_phase.sh"
FINISH = ROOT / ".claude/skills/finish-phase/scripts/finish_phase.sh"
ENV = {**os.environ, "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


def git(cwd, *args):
    """run git in cwd and return stdout."""
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True, env=ENV).stdout


@pytest.fixture
def clone(tmp_path):
    """a synthetic origin with one commit on master, cloned to main/internship-research-loop."""
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "master", str(origin)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "master", str(seed)], check=True)
    (seed / "README.md").write_text("synthetic\n", encoding="utf-8")
    git(seed, "add", "README.md")
    git(seed, "commit", "-q", "-m", "init")
    git(seed, "push", "-q", str(origin), "master")
    main = tmp_path / "main" / "internship-research-loop"
    subprocess.run(["git", "clone", "-q", str(origin), str(main)], check=True, env=ENV)
    return main


def sh(script, cwd, *args, **env):
    """return (exit code, stdout, stderr) of a phase script run in cwd."""
    r = subprocess.run(["bash", str(script), *args], cwd=cwd, capture_output=True, text=True, env={**ENV, **env})
    return r.returncode, r.stdout, r.stderr


#### start_phase.sh

def test_start_makes_a_worktree_on_a_new_branch(clone, tmp_path):
    """start makes a worktree on a new branch."""
    wts = tmp_path / "wts"
    code, out, err = sh(START, clone, "chore", "example-slug", WORKTREES_DIR=str(wts), SKIP_SETUP="1")
    path = wts / "internship-research-loop-chore-example-slug"
    assert code == 0, err
    assert f"worktree: {path}" in out and "branch: chore/example-slug" in out and "(origin/master)" in out
    assert git(path, "branch", "--show-current").strip() == "chore/example-slug"
    assert git(path, "rev-parse", "HEAD") == git(clone, "rev-parse", "origin/master")


@pytest.mark.parametrize("args, needle", [
    (("release", "x"), "type must be"),
    (("chore", "Bad_Slug"), "slug must be"),
    (("chore",), "usage"),
])
def test_start_refuses_bad_input(clone, tmp_path, args, needle):
    """start refuses bad input."""
    code, _, err = sh(START, clone, *args, WORKTREES_DIR=str(tmp_path / "wts"), SKIP_SETUP="1")
    assert code == 1 and needle in err


def test_start_refuses_an_existing_branch_or_folder(clone, tmp_path):
    """start refuses an existing branch or folder."""
    wts = tmp_path / "wts"
    git(clone, "branch", "chore/taken")
    assert sh(START, clone, "chore", "taken", WORKTREES_DIR=str(wts), SKIP_SETUP="1")[0] == 1
    (wts / "internship-research-loop-chore-free").mkdir(parents=True)
    code, _, err = sh(START, clone, "chore", "free", WORKTREES_DIR=str(wts), SKIP_SETUP="1")
    assert code == 1 and "already exists" in err


def test_start_outside_a_repo_is_not_run(tmp_path):
    """start outside a repo is not run."""
    code, _, err = sh(START, tmp_path, "chore", "x", WORKTREES_DIR=str(tmp_path / "wts"), SKIP_SETUP="1")
    assert code == 2 and err.startswith("VALIDATOR NOT RUN")


#### finish_phase.sh

@pytest.fixture
def branch(clone):
    """the clone on chore/example with one commit ahead of origin/master."""
    git(clone, "switch", "-q", "-c", "chore/example")
    (clone / "a.txt").write_text("synthetic\n", encoding="utf-8")
    git(clone, "add", "a.txt")
    git(clone, "commit", "-q", "-m", "add a")
    return clone


PASSING = {"TEST_CMD": "true", "LINT_CMD": "true", "MUTATION_CMD": "true"}


def test_finish_ready_prints_the_pr_command(branch):
    """finish ready prints the pr command."""
    code, out, err = sh(FINISH, branch, **PASSING)
    assert code == 0, err
    assert "ready: chore/example, 1 commit(s) ahead" in out and "gh pr create --base master --head chore/example" in out


@pytest.mark.parametrize("failing", ["TEST_CMD", "LINT_CMD", "MUTATION_CMD"])
def test_finish_stops_at_a_failing_check(branch, failing):
    """finish stops at a failing check."""
    code, out, err = sh(FINISH, branch, **{**PASSING, failing: "false"})
    assert code == 1 and "failed" in err and "gh pr create" not in out


def test_finish_fails_when_pytest_fails_after_a_good_sync(branch, tmp_path):
    """the default test step must run pytest and take its exit code."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "uv").write_text('#!/bin/sh\n[ "$1" = sync ]\n', encoding="utf-8")   # sync passes, pytest fails
    (bin_dir / "uv").chmod(0o755)
    code, out, err = sh(FINISH, branch, LINT_CMD="true", MUTATION_CMD="true",
                        PATH=f"{bin_dir}:{os.environ['PATH']}")
    assert code == 1 and "tests failed" in err and "gh pr create" not in out


def test_finish_refuses_a_dirty_tree(branch):
    """finish refuses a dirty tree."""
    (branch / "b.txt").write_text("synthetic\n", encoding="utf-8")
    code, _, err = sh(FINISH, branch, **PASSING)
    assert code == 1 and "not clean" in err


def test_finish_refuses_master_and_an_empty_branch(clone):
    """finish refuses master and an empty branch."""
    code, _, err = sh(FINISH, clone, **PASSING)
    assert code == 1 and "on master" in err
    git(clone, "switch", "-q", "-c", "chore/empty")
    code, _, err = sh(FINISH, clone, **PASSING)
    assert code == 1 and "no commits ahead" in err


def test_start_removes_its_branch_when_the_worktree_cannot_be_made(clone, tmp_path):
    """start removes its branch when the worktree cannot be made (found in C5: the sandbox fails it halfway)."""
    wts = tmp_path / "wts"
    wts.mkdir()
    wts.chmod(0o555)                                   # git cannot create the worktree folder here
    try:
        code, _, err = sh(START, clone, "chore", "blocked", WORKTREES_DIR=str(wts), SKIP_SETUP="1")
    finally:
        wts.chmod(0o755)
    assert code == 2 and "git worktree add failed" in err
    assert git(clone, "branch", "--list", "chore/blocked") == ""
