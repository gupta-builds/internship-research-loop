---
paths:
  - "core/**/*.py"
  - "ingestion/**/*.py"
  - "vault_writer/**/*.py"
  - "run_pipeline.py"
  - "recheck.py"
  - "enrich.py"
---
# Pipeline conventions
Applies when you edit the discovery and write path. Adds to CLAUDE.md.

| Rule | Why | Enforced by |
|---|---|---|
| Keep the unattended path zero-LLM: keyword, regex and structural logic only (`core/relevance.py` is the elaborate example). `enrich.py` is the one manual tool, run by a human, and it stays zero-LLM too. Never add an LLM SDK import, an LLM HTTP call or a prompt-shaped string; add the logic as a rule instead. | The scheduled runs have no human in the loop. | `check_conventions.py` |
| Make an eligibility check permissive by default: missing or ambiguous data passes, and only a named negative signal rejects, such as a denylist token like `_NON_US` in `core/filter.py`. Never reject on missing data. The write gate in `vault_writer/validate.py` is the one fail-closed exception. | A wrong reject silently drops a real posting before a human sees it. | `check_conventions.py` |
| Keep the write gate order in `vault_writer/validate.py`: `required_fields`, `not_duplicate`, `cross_source_duplicate`, `url_liveness`, `format_compliance`. The first failure wins. Put a new check where the cheap ones come first, and say why. | Free checks run before the one that makes a network call. | `check_conventions.py` |
| Never write a dossier to the vault unless `validate()` returned `passed` for that item. | The gate is the last check before the vault. | none |
| Cite real data on every new rule: the posting, company or fixture it was checked against, and the date, in a comment beside it. | A rule with no source cannot be checked later. | `check_conventions.py` |
| Before you report done, run `python3 .claude/skills/reviewing-code-changes/scripts/check_conventions.py --against origin/master`, or `/review-code` for the full review. | The script finds the mechanical misses. | none |
