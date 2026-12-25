# Copilot review instructions

Review against `CLAUDE.md` and the files in `.claude/rules/`; they are the only copy of this repo's rules. `scripts/ci/pr_gates.py` and `pytest` already enforce the mechanical ones, so report only behaviour bugs, data loss, private content in this public repo and changes outside the PR's stated scope. At most five comments, each `blocker` or `should-fix`, with `file:line`.
