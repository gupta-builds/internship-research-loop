---
name: start-phase
description: Makes a new worktree and task branch for one phase from origin/master and tells Anant where to start the next session. Start it by typing /start-phase with a type and a slug. Never pushes and never opens a PR.
disable-model-invocation: true
argument-hint: "<type> <slug>, where type is feature, fix, docs or chore"
allowed-tools: Read, Bash(git worktree list)
---
# Start phase
One phase is one branch in its own worktree and one PR. The input is: $ARGUMENTS

Follow the steps in order.

## Step 0: Check the input
- The input is two words: the type (`feature`, `fix`, `docs` or `chore`) and the slug (lowercase words joined by hyphens). If either is missing, ask Anant for it. Do not guess a slug.
- Run `git worktree list` to see what exists. A worktree marked `locked` belongs to another session: leave it alone.

## Step 1: Run the script
- Run `bash .claude/skills/start-phase/scripts/start_phase.sh <type> <slug>`.
- It makes a worktree, and git keeps `.git/worktrees` read-only inside the Bash sandbox. So this one command must run outside the sandbox (`dangerouslyDisableSandbox: true`). It has no allow entry, on purpose, so Anant sees a permission prompt and approves it. If he declines, stop and say nothing was made.
- The script fetches `origin`, makes `<worktrees>/internship-research-loop-<type>-<slug>` on a new branch `<type>/<slug>` from `origin/master`, and runs `uv sync` there. It never pushes and never calls `gh`.

## Step 2: Read the result
- On exit 0 the script prints three lines: `worktree: <path>`, `branch: <type>/<slug>` and `base: <short sha> (origin/master)`. Show all three as printed.
- On exit 1 it prints `REFUSED: <reason>` (a bad type or slug, the branch or the folder already exists). Show the line and ask Anant for a different slug. Do not delete the branch or the folder.
- On exit 2 it prints `VALIDATOR NOT RUN: <reason>` (no repo, no `origin/master`, `uv sync` failed). Show the output and stop.

## Step 3: Hand over the path
- Tell Anant to end this session and start the next one inside the `worktree:` path (`cd` there, then start Claude Code). A session runs the hooks, settings and path rules of the folder it starts in, so a session started here would run the wrong ones.
- This session does no work in the new worktree.

## Do not use for
Work that only reads (an audit, research, a review): stay in the main checkout and make no worktree. Removing a merged worktree: that is in the Worktree lifecycle of `docs/TWO_LAPTOP_WORKFLOW.md`. Pushing the branch.
