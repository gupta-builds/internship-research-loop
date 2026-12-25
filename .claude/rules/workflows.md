---
paths:
  - ".github/workflows/**"
---
# GitHub Actions workflows
Applies when you edit a workflow. Adds to CLAUDE.md. `python3 scripts/ci/pr_gates.py --pr N` runs the workflow lint the PR gate runs.

| Rule | Why | Enforced by |
|---|---|---|
| Keep every workflow free of model calls. | The scheduled runs are the unattended path. | none |
| Pass secrets only through `secrets.*`, by name. Never echo one. | The repo and its run logs are public. | none |
| Declare `permissions:` in every workflow, with the least access the job needs. | The default token is too broad. | `scripts/ci/pr_gates.py` |
| Never interpolate `github.event.*` or `github.head_ref` straight into a `run:` line. Pass it through `env:`. | A branch name or PR title would run as shell. | `scripts/ci/pr_gates.py` |
| Add a concurrency group outside `test.yml`, `pr-gates.yml` and `dependency-review.yml` only with a comment that says why. | A group can cancel a scheduled run. | none |
| Never edit `state/` or `logs/` by hand. | The scheduled workflows commit them as the bot. | `.claude/hooks/protect_files.py` |
