# ATS baseline, screening self-audit and letter mode
These rules live in the vault. This file says where each is and how the reviewer applies it. It does not restate the Standard. Read the named section, then judge the draft. A path below is relative to `$JARVIS_DIR`.

## Resume plan: the ATS baseline
- Source: `30_Order/Standards/Internship/Application Documents Standard.md`, Rules table, the row that starts "ATS baseline". The research behind it is `20_Progress/Internship/Building System/V0/Resume & Cover Letter - ATS Research Log.md`.
- A resume plan is text, not a layout, so judge only what a plan can break: a section name that is not a familiar one, a posting term used where the work does not truthfully match, and a repeated keyword for its own sake. Layout, fonts, page count and tables are checked on the DOCX later by `.claude/skills/generating-resume-docx/scripts/verify_docx.py`. Do not report them here.
- A posting term used without a matching source line is a `keyword` finding and also a gap in the claim ledger.

## Resume plan: the HackerRank self-audit
- Source: `20_Progress/Internship/Building System/V0/HackerRank Hiring-Agent Scoring Rubric.md`, the section "How this feeds Application Documents Standard / Resume Alteration", and the table and the "What actively hurts" list above it. The Standard's Rules table also requires the self-audit before a variant is approved.
- It is a self-audit, not a tool. Read the plan against it as questions:
  - Is anything called open source that is a personal repository?
  - Does every project have a working link?
  - Does any project read as tutorial-shaped?
  - Is a portfolio site or profile listed when the sources show one exists?
- Report a miss as a `grounding` or `keyword` finding with the line. A gap that only real work can close goes in needs_input, never in an edit that adds a line.
- Do not claim the rubric proves how a target company scores. The note calls it strong evidence about screening logic, not proof for one employer.

## Letter: the letter-mode rule
- Source: the same Rules table, the row that starts "Every application carries a cover letter", and the row after it on humanized letters.
- `tailored`: the letter opens with something specific to the company and uses real experiences from the sources.
- `bank`: assembled from `Main Cover Letter.md` fragments, with one company hook that cites its source.
- `none`: set only when the application form has no letter field or cannot accept one, read from the form and never from the tier. Every other application needs a letter, so a missing one is a REVISE finding. A posting that asks for a particular letter format overrides the default format.
- The letter length limit is in the Standard's Letter bank and is enforced by `humanizer_check.py` through `.claude/skills/humanizing-writing/scripts/data/limits.json`. Report a limit finding as the script printed it. A plan may state a reason to differ: pass that reason on, and leave the decision to Anant.
- A letter must not contain a line about passion for the mission, or a placeholder filled with a plausible fragment.

## Outreach drafts
- The recipient is named in a Contact note fact with a source. A recipient with no sourced name is a BLOCK, because the greeting rests on a guess.
- A follow-up restates only what the first message said. A new claim in a follow-up is an Extra fault.
- One ask. The script counts asks, and you check the count is right when two requests share one sentence.

## What the scripts do not catch
- The evidence check matches values, not sentences. Read for a true number on the wrong role, a stronger verb than the source supports and a sentence that is false though every token matches. `.claude/skills/checking-evidence/references/limits.md` has the full list.
- The humanizer finds words and patterns. The judgment checks are yours: checks 1, 2, 6, 7, 9, 10 and 11, described in `.claude/skills/humanizing-writing/references/checks.md`.
