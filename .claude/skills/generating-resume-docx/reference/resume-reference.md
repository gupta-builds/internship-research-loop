---
created: 2026-09-06
type: reference
tags: [internship-research-loop, resume, format-rules, plan-schema]
---

# Resume reference: layout, bank, plan and rules

The layout numbers were measured on the owner's `Main Resume.docx`. They are measurements, not text. The ATS baseline itself is in `.claude/skills/tailoring-resumes/references/ats.md`. Every example below is invented.

## Layout (data in `LAYOUT` in `generate_resume_docx.py`)

| Part | Value |
|---|---|
| Page | US Letter, 12240 x 15840 twips, margins 863 twips on every side |
| Font | Times New Roman everywhere; body 11 pt |
| Name | 20 pt bold, centred, 2.5 pt after |
| Under the name | one empty paragraph with the same tab stop, 1 pt after (`spacer_after_name`) |
| Contact lines | 11 pt, a right tab stop at 10514 twips, 1 pt after; links print their address without the scheme (`link_text: "url"`), blue (0000FF) and underlined |
| Section headings | 11.5 pt bold capitals, 6.5 pt before, 3 pt after, text taken from the bank |
| Entry line | bold left text, a real tab, then the dates; 1 pt after |
| Education line | a real tab, then the date; the bank's bold and italic runs when the text is unchanged, else no bold |
| Skills line | italic label and colon, then the items; 1 pt after |
| Bullets | a numbering definition: the Symbol-font bullet (U+F0B7), left 793, hanging 360 twips, 2.5 pt after; not the `List Bullet` style. The reference also holds an unused U+2022 list at 288 and 215 |
| Project paragraph | no bullet, left indent 73 twips, 2.5 pt after; the bank's runs (bold name, italic problem sentence, bold name again) when the line's text is unchanged, else the lead-in bold with its colon and regular text |
| Certifications | one comma-separated line, 0 pt after |
| Never | a header, footer, table, image, text box, a typed tab or a typed bullet |

## The bank (`Main Resume.bank.json`)

Made only by `extract_resume_bank.py`. It holds the DOCX `sha256`, the section headings, `header` (name and contact lines of `{text, url}` items), `education`, `skills`, `experience` (entries with `bullets`), `projects` and `certifications`. `education` and `projects` items also hold `runs`, a list of `[text, flags]` (`b`, `i`, `bi` or empty) that joins to the item's text. Ids are positional: `header`, `edu.N`, `skills.N`, `exp.N`, `exp.N.bM`, `proj.N`, `cert`. `tags` is empty until Anant fills it. A tab typed into the DOCX text and a real tab element both read as a tab. The extractor refuses any body element that is not a paragraph (a table, content control or tracked change), an unknown section heading, a bullet where it does not belong, a run element it does not read (such as a non-breaking hyphen or a line break) and any text it would otherwise drop.

## The plan (`<Role> - <Company>.plan.json`)

```json
{
 "variant": "ai", "bank_sha256": "<the bank's sha256>", "approved_by": null, "approved_on": null,
 "header": {"sources": ["bank:header"], "status": "draft"},
 "education": [{"text": "B.S. in Computer Science, Example University", "date": "Expected Spring 2030", "sources": ["bank:edu.1"], "status": "draft"}],
 "skills": [{"label": "Languages", "items": ["Python", "Go"], "sources": ["bank:skills.1"], "status": "draft"}],
 "experience": [{"title": "Example Robotics, Sampletown, ST", "dates": "June to August 2029", "sources": ["bank:exp.1"], "status": "draft",
   "bullets": [{"text": "Built a queue service in Go.", "sources": ["bank:exp.1.b1"], "status": "draft", "words": [5, 20]}]}],
 "projects": [{"lead_in": "Print Queue", "text": "a Go queue that hands jobs to idle machines.", "sources": ["bank:proj.1"], "status": "draft"}],
 "certifications": {"items": ["Intro to Git"], "sources": ["bank:cert"], "status": "draft"},
 "gaps": [], "skills_without_entry": [], "candidate_entries": []
}
```

Status is `draft`, `needs_input` or `approved`. `words` is optional and checked against the line. Other top-level keys (requirements maps, `human_facts`, questions) are kept and ignored. The contact lines always come from the bank.

## Rules the scripts enforce (exit 1, `REFUSED:` with every break)

- A line with no sources, a source that is not `bank:<id>`, `human:D<n>` or `repo:<command>:<YYYY-MM-DD>`, or a `bank:` id the bank lacks.
- A plan made from another bank (`bank_sha256`), or a bank whose `sha256` is not the DOCX's (stale).
- A final file with any line not `approved`, or without `approved_by` (a person's name; a model's name is refused) and `approved_on` (a date). A DRAFT preview skips both.
- More than 490 words or 12 bullets (only the numbered experience bullets count; project paragraphs do not); a word range that is negative, reversed or above the ceiling; a line with no visible words (format characters such as zero-width and bidi marks, and blank fillers, do not count as words).
- Any Unicode dash (every character of category Pd, and the minus sign), lone hyphen, leading hyphen-space, double hyphen outside a URL, arrow, middle dot, control character, line break or typed tab in the output or a plan field.
- An output path that is a directory, an existing file (without `--overwrite`), tracked, not git-ignored, or inside any worktree or clone of this repo. A DRAFT preview needs DRAFT in its file name and a final file must not have it.
- A plan nested deeper than 12 levels, or not a JSON object. Exit 2 (`CANNOT READ:`) is for a plan, bank or DOCX that is missing or cannot be opened.

The page-fit estimate is a warning only. The shared rules live in `docx_safety.py`.

## What the scripts cannot check

Page count (open the file in Word), ATS parsing, whether Word reads the tab elements as tabs, and whether a sentence is true. Truth is the evidence check's job and Anant's.
