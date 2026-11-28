#!/usr/bin/env bash
# internship-research-loop: start one phase in its own worktree (C5)
# Topic: fetch origin, make <worktrees>/internship-research-loop-<type>-<slug> on a new branch
# <type>/<slug> from origin/master, run uv sync there, and print the path, the branch and the
# base commit. It never pushes and never calls gh.
#
# Usage: start_phase.sh <type> <slug>        type: feature, fix, docs or chore
# Env:   WORKTREES_DIR  where worktrees go (default ~/projects/work/.worktrees)
#        SKIP_SETUP=1   skip uv sync (the tests use it)
# git worktree add writes .git/worktrees, which the Claude Code Bash sandbox keeps read-only:
# run this script outside the sandbox.
# Exit 0 made; 1 refused (bad type or slug, branch or folder exists, not on a clean base); 2 could not run.
set -euo pipefail

refuse() { echo "REFUSED: $1" >&2; exit 1; }       # a request this script will not carry out
not_run() { echo "VALIDATOR NOT RUN: $1" >&2; exit 2; }

[ "$#" -eq 2 ] || refuse "usage: start_phase.sh <type> <slug>"
type="$1"; slug="$2"
case "$type" in feature|fix|docs|chore) ;; *) refuse "type must be feature, fix, docs or chore, not '$type'" ;; esac
[[ "$slug" =~ ^[a-z0-9][a-z0-9-]*$ ]] || refuse "slug must be lowercase words joined by hyphens, not '$slug'"

top=$(git rev-parse --show-toplevel 2>/dev/null) || not_run "not inside a git repository"
common=$(cd "$top" && git rev-parse --path-format=absolute --git-common-dir)
repo=$(basename "$(dirname "$common")")             # the main checkout's folder name
base_dir="${WORKTREES_DIR:-$HOME/projects/work/.worktrees}"
branch="$type/$slug"
path="$base_dir/$repo-$type-$slug"

git -C "$top" fetch -q origin || not_run "git fetch origin failed"
git -C "$top" rev-parse -q --verify "refs/remotes/origin/master" >/dev/null || not_run "origin/master does not exist"
git -C "$top" rev-parse -q --verify "refs/heads/$branch" >/dev/null && refuse "branch $branch already exists"
git -C "$top" rev-parse -q --verify "refs/remotes/origin/$branch" >/dev/null && refuse "origin/$branch already exists"
[ -e "$path" ] && refuse "$path already exists"

mkdir -p "$base_dir"
if ! git -C "$top" worktree add -q -b "$branch" "$path" origin/master; then
    git -C "$top" branch -q -D "$branch" 2>/dev/null || true   # worktree add makes the branch before it can fail
    not_run "git worktree add failed; inside the Claude Code sandbox .git/worktrees is read-only, so run this outside it"
fi
git -C "$path" branch -q --unset-upstream 2>/dev/null || true   # a new phase branch tracks nothing until its first push
if [ "${SKIP_SETUP:-0}" != "1" ]; then
    (cd "$path" && uv sync -q) || not_run "uv sync failed in $path"
fi

echo "worktree: $path"
echo "branch: $branch"
echo "base: $(git -C "$path" rev-parse --short HEAD) (origin/master)"
