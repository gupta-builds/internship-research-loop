---
created: 2026-09-06
updated: 2026-12-14
type: reference
tags: [internship-research-loop, cover-letter, format-rules]
---

# Cover letter reference: layout, plan file and rules

This file governs the Word file only. What a letter says belongs to the writing-cover-letters skill and the Application Documents Standard.

## Layout (the generator's `LAYOUT`)

Measured 2026-12-14 on Anant's two reference letters (`Cover Letters/Technical Cover Letter.docx` and `Non Technical Cover Letter.docx` in the vault, private). Both agree on every row.

| Property | Value |
|---|---|
| Page and margins | US Letter, 1 inch on every side, one section, one column |
| Font | Times New Roman 12 pt, no bold, italic or colour, left-aligned |
| Spacing | 8 pt after every paragraph, line spacing 278 twips (1.16) |
| Body paragraphs | 0.5 inch first-line indent |
| Spacers | Two empty paragraphs: before the greeting and before the closing |
| Never | Header, footer, table, text box, image, hyperlink, field, page break |

Order: date, recipient lines, spacer, greeting, body paragraphs, spacer, closing, typed name, optional contact line. There is no sender block at the top.

Two choices where the reference letters vary or are silent:
- The technical letter leaves its last body paragraph unindented and the non-technical one indents all five. The generator indents every body paragraph.
- Neither reference letter has a contact line. The Standard's ATS baseline asks for a name and an email, phone or link in the body, so `contact_line` is a required key: a string, or `null` to leave it out on purpose. `verify_docx.py --kind cover` flags a letter with none.

## Mismatch with the Standard (owner decision)

The Application Documents Standard and this skill's old description said single-spaced, a blank line between paragraphs, and a typed name followed by the resume header's contact line. The reference letters use an indent, 8 pt after and no contact line. The generator follows the reference letters. The Standard's default length is 250 to 350 words; the generator warns outside 300 to 350 body words because its default shape is four paragraphs. Anant decides whether the Standard changes.

## Plan file (JSON, one per letter, private)

```json
{"date": "January 5, 2027", "recipient_lines": ["Hiring Team", "Northwind Robotics"],
 "greeting": "Dear Northwind Robotics Hiring Team,",
 "paragraphs": [{"slot": "hook", "text": "...", "words": [60, 90],
                 "sources": ["fact:F1", "resume:Example entry", "repo:docs/example.md", "url:https://example.com (read 2027-01-05)"],
                 "status": "draft", "needs_input": ["a question for Anant"]}],
 "closing": "Sincerely,", "name": "Sam Rivera", "contact_line": null, "approved_by": ""}
```

- Default shape: four body paragraphs (`hook`, `connection`, `evidence`, `gaps_close`), 300 to 350 body words, ceiling 400. The names are Anant's invented example.
- `sources` is never empty. Each entry starts with `resume:` (an entry in `Main Resume.md`), `fact:` (an id for a fact Anant stated), `repo:` (a path) or `url:` (a page, with `read YYYY-MM-DD`).
- `status` is `draft`, `needs_input` or `approved`. `approved_by` mirrors the Applying note's `stage: approved` and holds Anant's name. A text marker cannot show who typed it, so the rule is procedural: fill either only after Anant says he approves this plan, and the Applying note's `stage` stays the authoritative record.

## Rules the generator enforces

- Nothing is written unless every paragraph is sourced and `approved`, `approved_by` is set, and no paragraph still has `needs_input`.
- The one exception is `--draft`: unapproved paragraphs are allowed and the file name must contain `DRAFT`. A final file must not contain it.
- A paragraph's word count sits inside its own `words` range. The body is at most 400 words.
- No em dash, en dash or spaced hyphen in any field.
- The output is never inside this repo, and git must ignore it. A tracked path or a path a public repo could publish is refused.

## Where the older rules came from

Columbia University SEAS Career Center (read 2026-09-06): one page, Times New Roman, Arial, Calibri or Tahoma, 10 to 12 pt, 4 or 5 brief paragraphs. National American University Career Services (read 2026-09-06): one page, left-aligned, 1 inch margins. 250 to 350 words is the Standard's default, sourced in the vault's ATS Research Log. The reference letters outrank these where they differ.
