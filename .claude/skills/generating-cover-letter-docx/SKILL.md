---
name: generating-cover-letter-docx
description: Turns one approved, sourced cover letter plan (a JSON file) into a one-page Word letter in the layout of Anant's two reference letters, Times New Roman 12 pt, 1 inch margins, 0.5 inch first-line indent, no header, footer, table or image. Refuses a plan with an unsourced or unapproved paragraph, no approver, a body over 400 words, a dash, or an output path inside the repo or not git-ignored. A preview with DRAFT in its file name is the only file written before approval. Use when a letter plan has been approved and needs its Word file, or when Anant wants a DRAFT preview. Never use it to choose what the letter says.
---

# Generating a cover letter .docx

You are the last, mechanical step: format, not content. The writing-cover-letters skill drafts the plan, the checks run on it, and Anant approves it. You lay the approved text into the reference layout and tell the truth if it does not fit.

## Reference

[`reference/cover-letter-reference.md`](reference/cover-letter-reference.md) holds the layout, the plan file shape, the rules the generator enforces and the mismatch with the Standard. Read it before the first run.

## Precondition: approval is Anant's

Never set `approved_by` or a paragraph's `status: approved` on your own, and never edit a plan's sources to get past a refusal. Fill them only after Anant has said, in this session, that he approves this version of the content plan and the humanized draft; the marker holds his name. Without that, run only `--draft`. If the plan has not been through that gate, stop and say so.

## Steps

### 1. Plan file (low freedom)
The approved plan as JSON, text verbatim, never paraphrased here. `contact_line` comes from the `Main Resume.md` header at run time, or `null` only if Anant says to leave it out. The plan is private: keep it outside this repo, in `Cover Letters/Altered/<Role> - <Company>.plan.json`, and never commit it.

### 2. Generate (low freedom)
First run `git -C "$JARVIS_DIR" check-ignore -q "20_Progress/Internship/Cover Letters/Altered/<Role> - <Company>.docx"`. Exit 0 means ignored; any other exit means stop and tell Anant, because the vault repo is public. Then run `uv run python .claude/skills/generating-cover-letter-docx/scripts/generate_cover_letter_docx.py <plan> [--out FILE] [--draft]`. The output defaults to the vault's `Cover Letters/Altered/` folder, and the script checks the ignore rule again. Exit 1 prints `REFUSED:` with every break. Fix the plan only through the drafter or by asking Anant, then run again. Report every warning, even on success.

### 3. Verify (low freedom)
Reopen the file with python-docx (margins, font, paragraph count, word count), then run `python3 .claude/skills/generating-resume-docx/scripts/verify_docx.py <file> --kind cover`. A file that exits 1 or 2 is not linked: report the output and stop. Page count is never measured, so tell Anant to open the file in Word and check it is one page.

## Output format

```
## Cover letter generated: <Role> - <Company>

**File:** <path>.docx (DRAFT preview, or final)
**Verified:** <margins>, <font>/<size>, <paragraph count>, <word count>
**Warnings:** <none, or every warning returned>
**Not verified:** page fit
```

## What this skill does not do

- Does not choose, rewrite or "improve" the approved wording.
- Does not run the evidence or tone checks. They run on the plan before this skill.
- Does not set an approval marker, link the file to an Applying note or send anything.
- Does not shrink the font or margins to force a fit. It reports the warning.
