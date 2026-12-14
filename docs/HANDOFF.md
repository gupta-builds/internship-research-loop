# Handoff

Written by hand until a later phase ships a handoff skill. The SessionStart hook prints the live git and run facts; they are not stored here.

## Current goal
Land C5 (issue #68, branch `chore/claude-code-review`): `code-reviewer` and `/review-code`, `loop-verifier` with `loop_status.py`, `/start-phase`, `/finish-phase`, `/handoff`, and the "checks can fail" mechanism. Then C6 (issue #69).

## Done
- C1 (PR #77), C2 (PR #84), C3 (PR #90), the C2 follow-up (PR #93) and C4 (PR #96) are merged.
- C5 (this branch, not merged):
  - `review-loop-change` became `reviewing-code-changes` by `git mv`, with branch, worktree, protected-file and mutation-row checks; `code-reviewer` (no Write or Edit, verdict hook) and `/review-code` run it.
  - `loop-verifier` reports only what `loop_status.py` printed (tests, workflow runs, dossier counts, the manifest, open issues mapped to the code's filing triggers).
  - `/start-phase` and `/finish-phase` run `start_phase.sh` and `finish_phase.sh`, which make a worktree or check a phase is ready; both run outside the Bash sandbox and have no allow entry. `/handoff` rewrites this file after Anant confirms the Next list.
  - "Checks can fail": `scripts/check_mutations.py` runs every row of `tests/claude_layer/mutations.json` (114 rows, all caught); the lint fails when a hook, skill script, the lint or the runner has no row, and when `CLAUDE.md` lacks the Done means sentence.
  - Retired `testing`, `testing-tools` and the old `loop-verifier`; LEGACY is empty.
  - Proofs: `/review-code` calibration returned BLOCK on a bad diff and PASS on a clean one; `code-reviewer`'s frontmatter hook fires; `loop-verifier` reported only `loop_status.py` output; `start_phase.sh` made and removed a throwaway worktree.
- Protected edits in C5 (session launched with `RULES_UNLOCK=1`, each approved by Anant or forced by the approved rename):
  - `CLAUDE.md`: the Done means sentence Anant approved, and `/review-loop-change` renamed to `/review-code` in Rules.
  - `.claude/rules/conventions.md`: the `check_conventions.py` path and `/review-code`, after the rename.
  - `.claude/settings.json`: allow entries for `loop_status.py` and `check_conventions.py`, as Anant chose.

## Next
1. Anant reviews and merges the C5 PR, then runs `git pull --ff-only` and `graphify update .` in the main checkout.
2. C6 (`chore/claude-codex-mirror`, issue #69) starts from `origin/master` after that merge, in the same session.
3. A vault session edits the Program Standard's file-name line to "the dossier's file name" and decides what to do with the 74 vault notes that still name retired agents (list in the C2 run note).

## Constraints carried forward
- "Never merge, never push to master, never --no-verify, never plain --force, never git add -A or git add ."
- "The repo and the vault are public: no application content or private note content anywhere."
- "No LLM in any script or hook."
- "A check is real only if it can fail": each phase shows a named test going red under a mutation, run with bytecode cleared (a same-size, same-second edit can leave a stale `.pyc` that hides it).
- A vault write goes only through `/promote`, `/prepare-application` or `/daily-batch` and their consent questions. Tracker notes are created at submission, never at promotion.
- The settings edit comes last after every rebase.

## Decisions
- 2026-11-26 | `lint_note.py` decides from the vault linter's `FIT:` line | the linter exits 0 on a failing note | C2 build
- 2026-11-27 | Program and Contact notes take the dossier's file name | Anant chose it over `<year>-<Company>-<Role>`; the Program Standard line is out of date | C2 follow-up
- 2026-11-27 | `Agent(note-writer)` is not on the allow list | dispatching the writer should still prompt; the consent gate is the only step before a vault write | C2 follow-up
- 2026-11-27 | the vault `.gitignore` ignores `Programs/*`, `Applying/*`, `Tracker/*` and `Cover Letters/*`, and Anant untracked them with `git rm --cached` | the vault repo is public | Anant, C2 follow-up
- 2026-11-27 | `AGENTS.md` and `.codex/` still name the retired skills and agents | C6 rebuilds both | C2 prompt
- 2026-11-27 | `verify_docx.py` reads fonts and the word ceiling from the two generators | one copy of each number | C3 build
- 2026-11-28 | `finding-resources` is owned by `company-researcher` only; the drafter's brief carries the vault paths | one owner per procedure skill | Anant, C4
- 2026-11-28 | `checking-evidence` and `humanizing-writing` are shared by name in `SHARED_OWNERS` | the Design gives both checks to the drafter and the reviewer | Anant, C4
- 2026-11-28 | the guard covers application documents only | `/promote` writes Program and Contact notes after consent | Anant, C4
- 2026-11-28 | the commands ask Anant for `tier`, `resume_variant` and `letter_mode` when a dossier lacks them | none of the 357 dossiers read carries them | C4 build
- 2026-11-28 | "checks can fail" is a CLAUDE.md sentence, a mutation list, a runner and a lint rule | a check counts only after a named test went red under a deliberate break | Anant, C5
- 2026-11-28 | `start_phase.sh` and `finish_phase.sh` get no allow entry and run outside the sandbox | they make worktrees and edit files under `.claude/` | Anant, C5
- 2026-11-28 | no synthetic Applying note in the vault; the Log is proved on fixtures with `applying_log.py` | a synthetic note would need cleaning up | Anant, C4
- 2026-12-13 | every application carries a humanized cover letter; `letter_mode: none` is set only when the application form has no letter field, read from the form and never from the tier | Anant, 2026-12-12; the vault Standards say so | chore/cover-letter-rule
- 2026-12-13 | when `mark_applied` and the archive step exist (planned for P7), `letter_mode: none` is the only case where the `Sent/` packet has no letter DOCX and the step may go on without one; any other missing letter blocks both | the Application Documents Standard's Sent row | chore/cover-letter-rule

## Open questions
- [ ] LibreOffice is not installed, so `verify_docx.py` never measures page count.
- [ ] `limits.json` is not in `protect_files.py`'s list.
- [ ] The live Applying Log check, the consent questions asked live, and the Documents and Link steps end to end wait for the first real application (C7 list).
- [ ] The `the-plan` MCP server is a second vault; the guard does not judge it.
- [ ] When Jina has credit again, re-read the posting used for the `/promote` proof: the live page said "Summer 2027" through a summary, the dossier copy said "winter or summer 2027".
- [ ] Whether `Agent(company-researcher)` removed a prompt is not shown.
- [ ] `check_conventions.py` diffs only against HEAD, so the reviewer reads another branch's diff by hand.
- [ ] The live vault shows 258 manifest paths missing and 177 dossiers not in the manifest (`loop_status.py`, 2026-11-28); no cause checked.
