---
name: generating-resume-docx
description: Turns one sourced, approved resume plan (a JSON file) and the bank read from Main Resume.docx into a one-page Word resume in the layout of that file, Times New Roman 11 pt, 0.6 inch margins, real tab stops and real Word bullets, no header, footer, table or image. Refuses a plan with an unsourced or unapproved line, no human approver, a body over 490 words or 12 bullets, a dash, an arrow or a middle dot, a stale bank, or an output path inside the repo or not git-ignored. A preview with DRAFT in its file name is the only file written before approval. Use when a resume plan needs its Word file or a DRAFT preview, or when the bank must be rebuilt after Main Resume.docx changed. Never use it to choose what the resume says.
---

# Generating a resume .docx

You are the mechanical step: format, not content. The tailoring-resumes skill plans, the two check scripts run on the plan, and Anant approves it. You lay the approved lines into the reference layout and tell the truth if they do not fit.

## Reference

[`reference/resume-reference.md`](reference/resume-reference.md) holds the layout numbers, the bank and plan shapes, every rule the scripts enforce and what they cannot check. Read it before the first run.

## Files

All three live under `$JARVIS_DIR/20_Progress/Internship/Resumes/` and stay out of this repo.
- `Main Resume.docx`: the one source of truth. Only Anant edits it.
- `Main Resume.bank.json`: a deterministic copy of it, made by the extractor. Never edit it by hand.
- `Altered/<Role> - <Company>.plan.json`, then `... DRAFT.docx`, then `... .docx`.

## Precondition: approval is Anant's

Never set `approved_by`, `approved_on` or a line's `status: approved` on your own, and never edit a plan's sources to get past a refusal. Fill them only after Anant has said, in this session, that he approves this version of the plan and the humanized text. `approved_by` holds his name, never a model's. Without that, run only `--draft`. If the plan has not been through the checks, stop and say so.

## Steps

### 1. Read the bank (low freedom)
`uv run python .claude/skills/generating-resume-docx/scripts/extract_resume_bank.py extract` writes the bank. It leaves a current bank alone and refuses to replace a stale one. After Anant edits the DOCX, run it again with `--refresh`; the old bank is kept beside the new one. Then run `... extract_resume_bank.py check`: exit 1 means the bank is stale, so stop. It also lists, by paragraph number, any em dash, en dash, arrow, middle dot or typed tab in the DOCX. Those are Anant's to fix in Word; the generator maps them to plain words in the skeleton and refuses any that survive.

### 2. Make the skeleton (low freedom)
`uv run python .claude/skills/generating-resume-docx/scripts/generate_resume_docx.py skeleton "$JARVIS_DIR/20_Progress/Internship/Resumes/Main Resume.bank.json" --variant <name> --out "$JARVIS_DIR/20_Progress/Internship/Resumes/Altered/<Role> - <Company>.plan.json"`. Every line copies a bank line, cites `bank:<id>` and has status `draft`. The script checks the output path for you (not tracked, git-ignored, not in any worktree or clone of this repo) and refuses to overwrite a file unless you pass `--overwrite`.

### 3. Tailor the plan (medium freedom)
Edit the plan: drop lines, reorder bullets, rephrase only as the tailoring-resumes rules allow. Cite a source on every line: `bank:<id>`, `human:D<n>` for a fact Anant stated (write what he said under `human_facts`), or `repo:<command>:<date>` for a new candidate entry, which stays `needs_input`. Record what has no evidence under `gaps`, skills with no bullet under `skills_without_entry`, and anything new under `candidate_entries`. Never add a database, authentication, tool call, library, link or number the bank does not hold. To fill a gap, ask Anant these, one at a time: scope, his role, dates, tools, database, authentication, tool calls, outcome, a link. His answers go into `Main Resume.docx` by his hand; then run step 1 again. The plan never carries an answer the DOCX lacks, except as a cited `human:` line.

### 4. Check, then preview (low freedom)
Run the evidence and humanizer checks on the plan's text and fix what they flag, up to two rounds, never weakening a check. Then `uv run python .claude/skills/generating-resume-docx/scripts/generate_resume_docx.py build "<plan>" --draft`. Exit 1 prints `REFUSED:` with every break; exit 2 means a file is missing or unreadable. Reopen the DRAFT with python-docx (margins, fonts, tab stops, paragraph and bullet counts) and run `uv run python .claude/skills/generating-resume-docx/scripts/verify_docx.py "<DRAFT file>" --kind resume`. A file that exits 1 or 2 is not linked: report the output and stop.

### 5. Final file (low freedom, after approval only)
When Anant has approved, set `approved_by` and `approved_on` and every line's status to `approved` as he directs, then run `... generate_resume_docx.py build "<plan>"` and verify again. Report every warning. Page count is never measured: tell Anant to open the file in Word and report the pages. The human act of approving is recorded in the Applying note's `stage`, not in the plan.

## Output format

```
## Resume generated: <Role> - <Company>

**File:** <path>.docx (DRAFT preview, or final)
**Verified:** <margins>, <font>/<size>, <word count>, <bullet count>, <verify_docx result>
**Warnings:** <none, or every warning returned>
**Gaps and questions:** <gaps, skills_without_entry, needs_input>
**Not verified:** page fit, ATS parsing
```

## What this skill does not do

- Does not choose, rewrite or "improve" the approved wording.
- Does not run the evidence or tone checks on its own output; they run on the plan first.
- Does not set an approval marker, link the file to an Applying note or send anything.
- Does not shrink the font or margins to force a fit. It reports the warning.
- Does not edit `Main Resume.docx` or the bank.
