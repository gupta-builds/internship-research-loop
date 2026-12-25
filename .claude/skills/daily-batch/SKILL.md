---
name: daily-batch
description: Prepares up to five applications ahead of apply day (research, drafts, checks, independent review and the approval table). Start it by typing /daily-batch. Never submits, sends or posts anything.
disable-model-invocation: true
argument-hint: [up to five dossier file names, or leave empty to read the Apply Queue]
allowed-tools: Read, Grep, Glob, Agent, AskUserQuestion, mcp__jarvis__vault_read, mcp__jarvis__vault_list, Bash(python3 .claude/skills/finding-resources/scripts/check_vault_reachability.py), Bash(python3 .claude/skills/prepare-application/scripts/applying_log.py *), Bash(python3 .claude/hooks/verdict_check.py --file *), Bash(python3 .claude/skills/generating-resume-docx/scripts/verify_docx.py *), Bash(git -C * check-ignore *), Bash(mktemp *)
---
# Daily batch
Prepare up to five applications so that apply day is only review and submit. It is /prepare-application run for several items at once, with research added and the questions batched. The input is: $ARGUMENTS

Follow the steps in order. Do not skip one. The main session asks every question and owns every consent gate.
Agent rules for every dispatch: the agent cannot ask Anant and cannot spawn agents. Pass drafts and paths inline. Never pass this conversation.
Log rule: as in /prepare-application, with `daily-batch` as the command: `python3 .claude/skills/prepare-application/scripts/applying_log.py --format daily-batch <step> <done|waiting> "<detail>"`, appended by `note-writer`.

## Step 0: Preflight
- Read the session-start context the hook printed. Stop and say so if the tree is dirty on a branch you did not start, or if `$JARVIS_DIR` is not set. Run `python3 .claude/skills/finding-resources/scripts/check_vault_reachability.py`; exit 1 stops the batch.
- Take the dossier names from the input. With none, read `20_Progress/Internship/Applying/Apply Queue.md`. It is a generated note planned for P7 and may not exist: then ask Anant for the dossier file names. Take at most five.
- Run the ready test of /prepare-application Step 0 on each item. Ask Anant once, for all items, to confirm none is screened out for a PhD, clearance or citizenship requirement. Drop an item that fails and say why. Do not fix it.
- An item with an Applying note resumes where `applying_log.py` says. Run it on each such note.

## Step 1: One consent for all notes
- An item with no Program note is dropped here: say "run /promote first" and move on.
- Check each Applying note path with `git -C "$JARVIS_DIR" check-ignore -q "<path>"`. An item whose path is not ignored is dropped with the reason.
- List every note you will create or update, one line each: each Applying note to create at `stage: Preparing` (only for items with none), and the writes each Applying note gets during the batch: one Log line per step, `stage: awaiting-approval` when the table is shown, and `resume_version`, `cover_letter` and the Documents line once approved files exist. Moving `stage` to `approved` still waits for Anant's word at Step 6. Ask Anant once: "Write these N changes?" Silence is not yes.
- A sourced addition to a Program note's Company Information or a Contact note's Facts comes back from Step 2, so it gets its own consent question there, listed the same way.

## Step 2: Deeper research in parallel
- Send one message with one `company-researcher` call per item. Give each only its own dossier path, its Program note path and the company. Tell it to read the Program and Contact notes first and to return only what they do not already hold: the team and projects behind the role, the stack and the requirements, and new sourced contacts.
- Collect `needs_input` from all items and ask Anant the questions together, in one list. List the sourced Program and Contact additions one line each and ask once: "Write these N additions?" Only the ones he approves are written in Step 3.

## Step 3: Write the notes, one at a time
- For each approved item, call `note-writer` serially: create the Applying note only if none exists (create-only, so a resumed item's Log and `stage` are never overwritten), then apply the approved Program and Contact additions, then log `gates done`. The vault syncs on its own timer, so writes never run in parallel.

## Step 4: Draft in parallel
- Send one message with one `application-drafter` call per item, briefed as /prepare-application Step 1 says (first prompt line `APPLICATION: <dossier file name>`), with the item's fact sheet from Step 2 added.
- Ask Anant the combined `needs_input`. Send each waiting item's answers to its own drafter with SendMessage: it is the same round, and a new dispatch would use up the revision. Log `draft done` or `draft waiting` per item.

## Step 5: Review in parallel
- Send one message with one `application-reviewer` call per item, with `APPLICATION: <dossier file name>` as the first prompt line, the drafts inline and the source paths, never the drafting report.
- Save each report with `mktemp` and run `python3 .claude/hooks/verdict_check.py --file <report>`. A report that exits 2 is sent back once.
- Round limit: an item that is REVISE gets one revision by its drafter and one re-review. After two rounds, stop on that item and keep its flags for the table. Log `review done` or `review waiting` per item; every `review` line names its round, `round 1` or `round 2`.

## Step 6: Approval table
- Show one table: item, tier, verdict, script exit codes, gaps, open flags. Set each item's `stage` to `awaiting-approval` through `note-writer` when you show it, and log `approval waiting`.
- Ask which items Anant approves. He approves the content plan and the humanized draft together, which gives the two approvals the Application Documents Standard names. Approving only the plan leaves the item at `awaiting-approval`.
- For each approved item, set `stage` to `approved` through `note-writer` and log `approval done` with the verdict and the round. Only Anant's word moves a stage. Items not approved stay at `awaiting-approval` with the flags in the Log.

## Step 7: Documents
- For each approved item, follow generating-resume-docx, and generating-cover-letter-docx unless `letter_mode` is `none`. A file that fails `verify_docx.py` is not linked. Log `documents done` or `documents waiting`.
- Link the files as /prepare-application Step 5 says, only when they exist, and log `link done`.

## Step 8: Stop
- Report what was prepared, what is waiting on Anant, and what failed and why. An item with no linked cover letter is not ready unless `letter_mode` is `none`; say so. Do not submit, send or post anything. Apply day is Anant's.
- Cut short: end with one line `needs_confirmation: {gate} {detail} - {resume}` per unfinished item.

## Do not use for
A single application: /prepare-application. A dossier with no Program note yet: /promote first.
