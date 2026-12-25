---
name: handoff
description: Rewrites docs/HANDOFF.md from this session after Anant confirms the Next list and the constraints in his own words, then shows the diff. Start it by typing /handoff. Writes nothing before he answers.
disable-model-invocation: true
allowed-tools: Read, AskUserQuestion, Edit(docs/HANDOFF.md), Bash(git log *), Bash(git status --short), Bash(git branch --show-current), Bash(git diff docs/HANDOFF.md)
---
# Handoff
The file `docs/HANDOFF.md` is how the next session learns where this phase stands. A hook prints the live git facts at session start, so the file holds only what git cannot say. Follow the steps in order.

## Step 0: Read
- Read `docs/HANDOFF.md` in full. Run `git branch --show-current`, `git status --short` and `git log origin/master..HEAD --oneline`.
- If the Next section of the file disagrees with git (a step it calls pending is already committed, or the reverse), trust git and say which line disagreed.

## Step 1: Draft
Draft the file in this conversation first. Do not write it yet. Keep the file's existing headings, in this order:
- **Current goal**: the phase and its issue, in one or two sentences.
- **Done**: what this phase finished, by facts from `git log` and this session. Keep earlier phases to one line.
- **Next**: a numbered list of what comes after, naming who does each step and each PR by its `#number`, so the session-start hook can flag a merged one.
- **Constraints carried forward**: the rules that still hold, kept from the old file unless Anant drops one.
- **Decisions**: one line each, dated, in the form `date | decision | reason | who`. Keep the old lines and add this session's.
- **Open questions**: checkboxes. Tick one only when this session settled it. Remove none without saying so.

## Step 2: Ask
- Show Anant the draft Next list and the draft constraints. Ask with AskUserQuestion that he confirm each, or give the corrected version in his words. A constraint he words himself stays in his words, in quotes.
- Silence is not yes. If he does not answer, stop and write nothing.
- A fact you cannot source from git or this session is a gap. Put it under Open questions and do not state it as done.

## Step 3: Write and show
- Only after he answers, edit `docs/HANDOFF.md` with his wording applied. Keep the one-line intro under the title.
- Run `git diff docs/HANDOFF.md` and show the diff as printed. Say that the file is not committed: the main session commits it by name.
- Put no application content, contact name or secret in the file. The repo is public.

## Do not use for
Anything other than `docs/HANDOFF.md`. Committing or pushing. Writing to the Jarvis vault: that goes through `/promote`, `/prepare-application` or `/daily-batch`. Deciding for Anant what comes next.
