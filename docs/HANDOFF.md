# Handoff

Written by hand until a later phase ships a handoff skill. The SessionStart hook prints the live git and run facts; they are not stored here.

## Current goal
Land C4 (issue #67, branch `chore/claude-application-flow`): the drafter and reviewer agents, the four application skills, `/prepare-application` and `/daily-batch`, and `private_path_guard.py`. Then C5 (issue #68).

## Done
- C1 (PR #77), C2 (PR #84), C3 (PR #90) and the C2 follow-up (PR #93, issue #87) are merged.
- C4 (this branch, not merged):
  - Agents `application-drafter` and `application-reviewer`; skills `tailoring-resumes`, `writing-cover-letters`, `drafting-outreach`, `reviewing-applications`; commands `/prepare-application` and `/daily-batch` with `applying_log.py`.
  - `private_path_guard.py` blocks an application document from any vault path git does not ignore, in the Applying, Cover Letters/Altered, Resumes/Altered, Sent and Tracker/Each One folders. Programs and Contacts are not guarded.
  - The lint's `SHARED_OWNERS` names the drafter and reviewer as the exact owners of `checking-evidence` and `humanizing-writing`; `PENDING_OWNER` is empty. `REQUIRED_HOOKS` fails when the guard is not registered.
  - Retired `applying`, `cover-letter-builder`, `tailoring-application`; the generator skills write into `Altered/` after an ignore check and run `verify_docx.py`.
  - The five C3 checks the C2 follow-up's mutations got past now have tests that go red under them.
  - Proofs: the reviewer's frontmatter hook fires in this worktree; a fixture walk of `/prepare-application` reached the approval table with a Log line per step; reviewer calibration correct on four synthetic packets; a live `vault_write` into `Sent/` was blocked by the wired guard; 36 mutations of the C4 checks and 6 of the C3 checks red, then green; independent Sonnet review findings fixed.
- Protected edits in C4 (session launched with `RULES_UNLOCK=1`): `.claude/hooks/private_path_guard.py` (new) and `.claude/settings.json` (the guard's PreToolUse entry and six allow entries).

## Next
1. Anant reviews and merges the C4 PR, then runs `git pull --ff-only` and `graphify update .` in the main checkout.
2. C5 (`chore/claude-code-review`, issue #68) starts from `origin/master` after that merge, in the same session.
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
- 2026-11-28 | no synthetic Applying note in the vault; the Log is proved on fixtures with `applying_log.py` | a synthetic note would need cleaning up | Anant, C4

## Open questions
- [ ] LibreOffice is not installed, so `verify_docx.py` never measures page count.
- [ ] `limits.json` is not in `protect_files.py`'s list.
- [ ] The live Applying Log check, the consent questions asked live, and the Documents and Link steps end to end wait for the first real application (C7 list).
- [ ] The `the-plan` MCP server is a second vault; the guard does not judge it.
- [ ] When Jina has credit again, re-read the posting used for the `/promote` proof: the live page said "Summer 2027" through a summary, the dossier copy said "winter or summer 2027".
- [ ] Whether `Agent(company-researcher)` removed a prompt is not shown.
