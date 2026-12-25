---
name: prepare-application
description: Prepares one application for Anant's approval (the Applying note, the drafts, both checks, an independent review and the approval table), then writes and links the DOCX files after he approves. Start it by typing /prepare-application. Never submits, sends or posts anything.
disable-model-invocation: true
argument-hint: [dossier file name]
allowed-tools: Read, Grep, Glob, Agent, AskUserQuestion, mcp__jarvis__vault_read, mcp__jarvis__vault_list, Bash(python3 .claude/skills/finding-resources/scripts/check_vault_reachability.py), Bash(python3 .claude/skills/prepare-application/scripts/applying_log.py *), Bash(python3 .claude/hooks/verdict_check.py --file *), Bash(python3 .claude/skills/generating-resume-docx/scripts/verify_docx.py *), Bash(git -C * check-ignore *), Bash(mktemp *)
---
# Prepare application
One tier 1 or tier 2 application, from a ready dossier to documents Anant approved. The input is: $ARGUMENTS

Follow the steps in order. The main session asks every question and owns every consent gate. The agents cannot ask Anant anything, so their questions come back as `needs_input` and you ask them.
Agent rules for every dispatch: pass the drafts and paths inline, never this conversation. The first line of every drafter and reviewer prompt is `APPLICATION: <dossier file name>`. The `round_cap.py` hook counts it and denies a third drafter or reviewer dispatch; on a denial log `review waiting` and ask Anant. Only Anant resets the count.
Log rule: each step ends with one Log line on the Applying note. Make it with `python3 .claude/skills/prepare-application/scripts/applying_log.py --format prepare-application <step> <done|waiting> "<detail>"` and have `note-writer` append it under `## Log`. The steps are `gates`, `draft`, `review`, `approval`, `documents`, `link`.

## Step 0: Gates
- Run `python3 .claude/skills/finding-resources/scripts/check_vault_reachability.py`. If it exits 1, stop and say so.
- Find the dossier under `10_Areas/Career/Internships/List/Dossiers/` in `$JARVIS_DIR`, searching every subfolder. Read its frontmatter and posting text.
- `tier`, `resume_variant` and `letter_mode` come from the dossier. None of the 357 dossiers read on 2026-11-28 carried any of the three, so ask Anant with AskUserQuestion for each one missing, as /promote does for the tier, offering the values the Application Documents Standard's Rules table gives for `resume_variant` and `letter_mode`. Offer `none` only if Anant has read the form and it has no letter field; the tier never sets it. A dossier that already says `none` counts as unset until Anant confirms that. Record his answers in the `gates` Log line.
- The dossier is ready when: the posting text was captured (not "No posting content fetched"); `own_deadline` or `deadline_posted` has not passed; `tier` is 1 or 2; `resume_variant` and `letter_mode` are known; and a Program note with the dossier's file name exists under `10_Areas/Career/Internships/Programs/`, in any subfolder. A tier 3 application has no Applying note: stop and say so. It still carries a `bank` letter, which this command does not draft. No Program note: stop and say "run /promote first".
- Ask Anant to confirm the posting is not screened out for a PhD, clearance or citizenship requirement. If any gate fails, stop and say which. Do not fix it.
- Read the Applying note `20_Progress/Internship/Applying/<dossier file name>.md`. If it exists, run `python3 .claude/skills/prepare-application/scripts/applying_log.py "$JARVIS_DIR/20_Progress/Internship/Applying/<dossier file name>.md"` and resume at the step it prints. A finding (exit 1) is a malformed Log line: show it and ask Anant before going on.
- If it does not exist, check the folder: `git -C "$JARVIS_DIR" check-ignore -q "20_Progress/Internship/Applying/<dossier file name>.md"`. Exit 0 is ignored; any other exit means the public vault repo would publish it, so stop and say so.
- Ask once, naming every write this run makes to the note: "Create the Applying note at stage Preparing; append one Log line per step; set `stage` to `awaiting-approval` when I show you the approval table; and, after you approve and the files exist, set `resume_version`, `cover_letter` and the Documents line?" Moving `stage` to `approved` still waits for your word at Step 3. Silence is not yes.
- On yes, call `note-writer` with the dossier file name, the Program note path, the Applying Standard, `stage: Preparing`, and create-only, so an existing note is never overwritten. Then log `gates done` with the tier, the variant and the letter mode.

## Step 1: Draft and plan
- Dispatch `application-drafter` with: the Applying note path, `tier`, `resume_variant`, `letter_mode`, the posting text, and the vault paths it may read, in this order of use: the Program note (Company Information is the company research), the Contact notes it links, `20_Progress/Internship/Resumes/Main Resume.md`, `20_Progress/Internship/Cover Letters/Main Cover Letter.md`, and the project notes `Main Resume.md` links. Name the documents wanted: a resume plan always, a letter unless `letter_mode` is `none` (the form has no letter field), outreach only when a Contact note has a sourced recipient. It does not search the web or the vault.
- It returns the drafts, the claim ledger, both script outputs, gaps and `needs_input`. If a script line reads `VALIDATOR NOT RUN`, stop on that draft and say so.
- Ask Anant the `needs_input` questions in one list. A gap he cannot fill stays a gap. If an answer changes a draft, send it to the same drafter with SendMessage: it is the same round, and a new dispatch would use up the revision. Log `draft done` with the gap count, or `draft waiting` while answers are pending.

## Step 2: Independent review
- Dispatch `application-reviewer` with the drafts inline, the source paths and the posting. Never pass the drafter's report, its script output or this conversation.
- Save the report with `mktemp` and run `python3 .claude/hooks/verdict_check.py --file <report>`. The reviewer's own hook runs the same check, so exit 2 here means it did not fire: send the report back once with the rejection text, and if it fails again, stop and show Anant.
- On REVISE, send the findings to `application-drafter` for one revision, then review again. After two rounds, stop on the item, log `review waiting` with the open flags, and show them to Anant. On BLOCK, log `review waiting`, show the finding and stop. On PASS, log `review done`. Every `review` line names its round, `round 1` or `round 2`.

## Step 3: Approval
- Show one table: document, verdict, evidence and humanizer exit codes, gaps, open flags. Below it, the content plan and the humanized draft in full. Set `stage` to `awaiting-approval` through `note-writer` when you show it, and log `approval waiting`.
- Ask Anant to approve the content plan and the humanized draft. Only his word moves `stage` to `approved`, through `note-writer`, with a Log line `approval done` naming the verdict and the round. Approving only the plan leaves `stage` at `awaiting-approval` and the draft waits.

## Step 4: Documents
- Follow generating-resume-docx for the approved plan, and generating-cover-letter-docx unless `letter_mode` is `none`. The letter comes from the approved plan saved as a plan file, and `approved_by` holds Anant's name only after his word at Step 3. Each skill checks the `Altered/` folder is ignored before it writes and runs `verify_docx.py` after. A file that fails is not linked.
- Overwrite in place until `date_applied` is set. Never name a file `v1` or `v2`. Log `documents done` with the file names, or `documents waiting` with the failure.

## Step 5: Link
- Through `note-writer`, set `resume_version` and `cover_letter` on the Applying note only for files that exist, add the one-line Documents summary, and log `link done`. Show Anant the paths.

## Step 6: Stop
- Report what is ready and what waits on Anant. An application with no linked cover letter is not ready unless `letter_mode` is `none`; say so. Submitting, sending outreach and recording the application are his. Until `mark_applied` exists (planned for P7), the by-hand steps in the Internship Pipeline (step 7) apply.
- Cut short: end with one line `needs_confirmation: {gate} {detail} - {resume}`, where resume is the step `applying_log.py` will print next.

## Do not use for
Five applications at once: /daily-batch. A lead with no Program note: /promote first. A tier 3 application: there is no Applying note to prepare.
