---
name: finish-phase
description: Checks that a phase branch is ready for its PR (clean tree, tests, Claude-layer lint, mutation runner), runs the code review, and shows the push and PR commands for Anant. Start it by typing /finish-phase. Never pushes and never opens the PR.
disable-model-invocation: true
allowed-tools: Read, Grep, Glob, Agent, Bash(git diff --stat *), Bash(python3 .claude/hooks/verdict_check.py --file *), Bash(mktemp *)
---
# Finish phase
The last step of a phase, run from inside the phase's worktree. Follow the steps in order.

## Step 0: Check the place
- Run it from the phase worktree on its task branch. If this session is on `master` or in the main checkout, stop and say so: the script refuses there anyway.
- Everything must be committed first. The main session commits by file name before this runs. Do not commit from here.

## Step 1: Run the script
- Run `bash .claude/skills/finish-phase/scripts/finish_phase.sh` outside the Bash sandbox (`dangerouslyDisableSandbox: true`). Its mutation step edits and restores files under `.claude/`, which the sandbox denies. It has no allow entry, on purpose, so Anant sees a prompt and approves it.
- The script stops at the first failure and runs: a clean tree and at least one commit ahead of `origin/master`, then the test suite, then the Claude-layer lint, then the mutation runner, then the seeded sampler (`sample_mutations.py`), which only reports: read its survivors and say what they are.
- On exit 1 it prints `NOT READY: <reason>`. On exit 2 it prints `VALIDATOR NOT RUN: <reason>`. On either, show the script's whole output as printed and stop. Do not fix the cause, do not retry with different commands, and do not go on to the review. A check that did not run is not a pass.

## Step 2: Review
- On exit 0, follow the steps of `/review-code` with the empty input, so the range is `origin/master...HEAD`. A command skill cannot be called by name from here, so read `.claude/skills/review-code/SKILL.md` and do its steps: dispatch `code-reviewer`, save the report with `mktemp`, check it with `python3 .claude/hooks/verdict_check.py --file <report>`, and show the verdict and findings.
- On REVISE or BLOCK, say the phase is not ready to push and stop. Anant decides what to change, and `/finish-phase` runs again after.

## Step 3: Show the commands
- On PASS, show the script's last lines as printed: the `ready:` line, then the `git push -u origin <branch>` command and the `gh pr create` command.
- Say plainly that nothing was pushed and no PR exists. Pushing and opening the PR are Anant's. The PR body follows `.github/pull_request_template.md` and the section "One phase = one branch = one PR" in `docs/TWO_LAPTOP_WORKFLOW.md`.
- Remind him that `docs/HANDOFF.md` is updated by hand at the end of a phase: `/handoff` does it.

## Do not use for
A branch with uncommitted changes. Pushing, opening or merging a PR. Reviewing without the checks: that is `/review-code`. Removing the worktree after the merge.
