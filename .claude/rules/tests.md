---
paths:
  - "tests/**"
---
# Tests

A test exists to catch a behaviour that breaks for a user or a run. A count of tests or mutation rows is never a goal or a success measure.

| Rule | Why | Enforced by |
|---|---|---|
| A build rewrites the tests of the code it touches: delete what no longer guards a behaviour, rewrite what the change made stale. | Tests go out of date with the code; an old test that still passes is not evidence. | none |
| A test calls the code with a realistic input and asserts what a user would see. Never assert the text of an instruction file, a module constant or a length. | Changing the never-submit rule to mean the opposite kept the lint's required phrase and passed (2026-12-12). | none |
| A new or rewritten test goes red under a mutation drawn by someone other than its author, then green after restore, with bytecode cleared. | The author's own mutation rows passed 114 of 114 while 16 independent mutations survived (2026-12-12). | `scripts/check_mutations.py` runs the listed rows; who draws them: none |
| Retire a test only after naming the behaviour it guarded and the test or hook that guards it now, or why the behaviour is gone. Record it in the PR body. Never retire one to make a change pass. | A deleted case hides a regression. | none |
| Never weaken an assertion or delete a case to make a test pass. Fix the code, or stop and say which case fails and why. | A weakened check reads as a passing one. | none |
| A pipeline fixture is a recorded public page or response; say where and when. Application content (resume, letter, message) is synthetic and says so. | This repo is public. | none |
| Patch the network, never call it: patch `requests.get` as `tests/test_sources.py` does, pass a fake `http_head`, or put a stub `gh` on `PATH`. | A test that reaches the network fails or passes for reasons outside the code. | none |
| A test for a new source follows `tests/test_schema_drift.py` until that file is parametrized in its own change. | One shape per source. | none |
| Run the changed file with `uv run pytest -q tests/<file>.py`, then the whole suite. Never pipe pytest output into `head`, `tail` or `grep`. | A pipe hides the exit code and the failures. | `.claude/hooks/bash_guard.py` blocks the pipe; `.claude/hooks/stop_gate.py` runs the suite |
