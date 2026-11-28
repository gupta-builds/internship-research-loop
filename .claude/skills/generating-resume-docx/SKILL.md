---
name: generating-resume-docx
description: Turns an already-approved resume bullet selection (from the tailoring-resumes skill) into a real, correctly-formatted `.docx` — single column, standard font, real Word bullets, section order matching Main Resume.md. This is the resume-side counterpart to generating-cover-letter-docx, and the other missing DOCX-generation mechanism named in Resume & Cover Letter - System Map.md. Use whenever an approved resume content plan needs to become a real Word document — never to choose which bullets appear.
---

# Generating a resume .docx

Format only, same division of labor as the cover-letter generator. By the time you run, the tailoring-resumes skill has planned, and Anant has approved in `/prepare-application` or `/daily-batch`, which `Main Resume.md` bullets appear and in what order, per the Application Documents Standard. Your job is laying that approved selection into a real, ATS-safe Word document.

## Reference

[`reference/resume-reference.md`](reference/resume-reference.md) — cites `Resume Alteration Standard` §8 directly, plus a fabricated example showing the exact section order and structure.

## Precondition

Confirm the bullet selection is already approved (the Applying note's `stage` is `approved`) before generating. If not, stop and say so.

## Steps

### 1. `python-docx` (low freedom)
Already in `requirements.txt` (`python-docx==1.2.0`, shared with the cover-letter generator).

### 2. Build the `ResumePlan` (medium freedom)
`name`/`contact_line` from `Main Resume.md`'s header, verbatim, identical to what the cover-letter generator uses. `education` from the Education section, generally unchanged. `skills` — the approved, possibly-reordered category list. `experience`/`projects` — each `Entry.header` verbatim from `Main Resume.md`; `bullets` the approved, possibly-reordered, possibly-rephrased-for-JD-terminology subset of that entry's real bullets. `certifications` usually unchanged. `objective` optional — omit the field entirely if the approved plan has none.

### 3. Generate, verify, report (low freedom)
Call `build_resume(plan, output_path)` in [`scripts/generate_resume_docx.py`](scripts/generate_resume_docx.py), `output_path` = `$JARVIS_DIR/20_Progress/Internship/Resumes/Altered/<Role> - <Company>.docx` (the Application Documents Standard, Spec). First run `git -C "$JARVIS_DIR" check-ignore -q "20_Progress/Internship/Resumes/Altered/<Role> - <Company>.docx"`: exit 0 means ignored; any other exit means stop and tell Anant, because the vault repo is public and a script's write is not seen by `private_path_guard.py`. Report every warning — a length warning past one page is a real per-application decision (Standard §8: two pages only where the target company's guidance explicitly says so), never resolved silently. Read the file back to confirm font/bullets/headings before reporting success.

### 4. Verify the file (low freedom)
Run `python3 .claude/skills/generating-resume-docx/scripts/verify_docx.py <file> --kind resume`. A file that exits 1 or 2 is not linked: report the output and stop.

## Output format

```
## Resume generated: <Role> - <Company>

**File:** <path>.docx
**Verified:** <font>/<size>, <bullet count>, <section headings present>
**Format warnings:** <none, or list every warning returned>
```

## What this skill does not do

- Does not select, reorder, or rephrase bullets — that's the tailoring-resumes skill's job (the application-drafter plans, Anant approves).
- Does not decide whether a two-page resume is warranted — reports the warning, lets the human decide.
- Does not touch `Main Resume.md` itself — read-only source.
