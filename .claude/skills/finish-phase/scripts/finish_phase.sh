#!/usr/bin/env bash
# internship-research-loop: check that a phase is ready for its pull request (C5)
# Topic: a clean tree on a task branch with commits, then the test suite, the Claude-layer lint,
# the mutation runner and the seeded sampler (report only), in that order; it stops at the first failure. On success it prints
# the gh pr create command for Anant. It never pushes, never calls gh and opens no PR.
#
# Usage: finish_phase.sh               (from inside the phase's worktree)
# Env:   TEST_CMD, LINT_CMD, MUTATION_CMD, SAMPLE_CMD replace the four checks (the tests use them)
# Exit 0 ready; 1 a check failed or the tree is not ready; 2 could not run.
set -euo pipefail

fail() { echo "NOT READY: $1" >&2; exit 1; }
not_run() { echo "VALIDATOR NOT RUN: $1" >&2; exit 2; }

top=$(git rev-parse --show-toplevel 2>/dev/null) || not_run "not inside a git repository"
cd "$top"
branch=$(git branch --show-current)
[ -n "$branch" ] || fail "detached HEAD; check out the phase branch"
case "$branch" in master|main) fail "on $branch; a phase runs on its own task branch" ;; esac
[ -z "$(git status --porcelain)" ] || fail "the tree is not clean; commit by file name or remove what is left"
git rev-parse -q --verify refs/remotes/origin/master >/dev/null || not_run "origin/master does not exist"
ahead=$(git rev-list --count origin/master..HEAD)
[ "$ahead" -gt 0 ] || fail "no commits ahead of origin/master"

step() {                                              # run one check; stop on its first failure
    local name="$1"; shift
    echo "== $name: $*"
    if bash -c "$*"; then echo "== $name: passed"; else fail "$name failed"; fi
}
step tests "${TEST_CMD:-uv sync -q && uv run pytest -q}"
step lint "${LINT_CMD:-uv run python scripts/lint_claude_layer.py}"
step mutations "${MUTATION_CMD:-uv run python scripts/check_mutations.py}"
step sample "${SAMPLE_CMD:-uv run python scripts/sample_mutations.py}"   # survivors do not fail the phase

echo "ready: $branch, $ahead commit(s) ahead of origin/master"
echo "next: run /review-code, then Anant pushes and opens the PR:"
echo "  git push -u origin $branch"
echo "  gh pr create --base master --head $branch --title \"<title>\" --body-file <body.md> --milestone \"Claude layer rebuild\""
