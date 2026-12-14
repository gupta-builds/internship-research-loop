#!/usr/bin/env python3
"""
internship-research-loop: generating-cover-letter-docx skill
Topic: lay one approved, sourced cover letter plan (a JSON file) into a one-page DOCX in the
layout of Anant's two reference letters. Format only: it never chooses what a letter says.

Usage: python3 generate_cover_letter_docx.py PLAN.json [--out FILE.docx] [--draft]
--out defaults to $JARVIS_DIR/20_Progress/Internship/Cover Letters/Altered/<plan name>.docx.
--draft is a preview: unapproved paragraphs are allowed and the file name must contain DRAFT.
Exit 0 written, 1 refused or a malformed plan (nothing is written), 2 the plan cannot be read or --out is missing.

The plan holds date, recipient_lines, greeting, paragraphs, closing, name, contact_line and
approved_by. Each paragraph holds slot, text, words ([min, max]), sources and status
(draft, needs_input or approved). Layout and rules are in reference/cover-letter-reference.md.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

try:
    from docx import Document
    from docx.shared import Inches, Pt
except ImportError:
    print("python-docx is not installed; run this through `uv run`.", file=sys.stderr)
    raise

APPROVED_FONTS = {"Times New Roman", "Arial", "Calibri", "Tahoma"}   # verify_docx.py reads this
ONE_PAGE_WORD_CEILING = 420      # the whole letter; verify_docx.py reads this
BODY_WORDS_DEFAULT = (300, 350)  # the body alone: a warning outside, not a refusal
BODY_WORD_CEILING = 400          # the body alone: a refusal above
REPO = pathlib.Path(__file__).resolve().parents[4]   # .claude/skills/<skill>/scripts/<file>

# the two reference letters, measured 2026-12-14 (US Letter, 1 in margins, Times New Roman 12 pt,
# 1.16 line spacing, 8 pt after, 0.5 in first-line indent on body paragraphs, two empty spacer paragraphs)
LAYOUT = {"page_in": (8.5, 11), "margin_in": 1.0, "font": "Times New Roman", "size_pt": 12,
          "line_spacing": 1.16, "space_after_pt": 8, "first_line_indent_in": 0.5}
STATUSES = ("draft", "needs_input", "approved")
SOURCE_RE = re.compile(r"^(?:resume|fact|repo):\S|^url:\S+.*\bread \d{4}-\d{2}-\d{2}")
DASH_RE = re.compile(r"[\u2010-\u2015\u2212]|\s-+\s|-{2,}")   # a Unicode dash or minus, a spaced hyphen, or a double hyphen


class PlanError(ValueError):
    """the plan or the output path breaks a rule; the message lists every break."""


#### the plan

def check_plan(plan, draft=False):
    """return (errors, warnings) for a plan; an error means nothing is written."""
    errors, warnings = [], []
    for key in ("date", "recipient_lines", "greeting", "closing", "name", "paragraphs"):
        if not plan.get(key):
            errors.append(f"plan has no {key}")
    if "contact_line" not in plan:
        errors.append("plan has no contact_line (a string, or null to leave it out on purpose)")
    approver = plan.get("approved_by")
    if not draft and not (isinstance(approver, str) and approver.strip()):
        errors.append("plan has no approved_by: only a human sets it, after the approval gate")
    fields = [("date", plan.get("date")), ("greeting", plan.get("greeting")), ("closing", plan.get("closing")),
              ("name", plan.get("name")), ("contact_line", plan.get("contact_line"))]
    fields += [(f"recipient line {n}", t) for n, t in enumerate(plan.get("recipient_lines") or [], 1)]
    body = 0
    for n, p in enumerate(plan.get("paragraphs") or [], 1):
        where = f"paragraph {n} ({p.get('slot', '?')})"
        text, status = p.get("text") or "", p.get("status")
        words = len(text.split())
        body += words
        sources = p.get("sources") if isinstance(p.get("sources"), list) else []
        if not sources:
            errors.append(f"{where} has no sources")
        for source in sources:
            if not SOURCE_RE.match(str(source)):
                errors.append(f"{where} has a source that is not resume:, fact:, repo: or url: with a read date")
        if status not in STATUSES:
            errors.append(f"{where} has status {status!r}, not one of {', '.join(STATUSES)}")
        elif status != "approved" and not draft:
            errors.append(f"{where} is {status}, not approved")
        elif status == "approved" and p.get("needs_input"):
            errors.append(f"{where} is approved but still has needs_input")
        low, high = p.get("words") or (0, 0)
        if not low <= words <= high:
            errors.append(f"{where} has {words} words, outside its range {low}-{high}")
        fields.append((where, text))
    for label, text in fields:
        if DASH_RE.search(str(text or "")):
            errors.append(f"{label} holds a dash or a spaced hyphen; use a comma, a colon or two sentences")
    if body > BODY_WORD_CEILING:
        errors.append(f"{body} body words, over the ceiling of {BODY_WORD_CEILING}")
    elif not BODY_WORDS_DEFAULT[0] <= body <= BODY_WORDS_DEFAULT[1]:
        warnings.append(f"{body} body words, outside the default {BODY_WORDS_DEFAULT[0]} to {BODY_WORDS_DEFAULT[1]}")
    if len(plan.get("paragraphs") or []) != 4:
        warnings.append("the default shape is four body paragraphs: hook, connection, evidence, gaps and close")
    total = sum(len(str(t or "").split()) for _, t in fields)
    if total > ONE_PAGE_WORD_CEILING:
        warnings.append(f"{total} words in all, likely over one page (soft ceiling {ONE_PAGE_WORD_CEILING}); page fit is not rendered")
    return errors, warnings


#### the output path

def check_output_path(path, draft=False):
    """return errors for an output path: not a DOCX, inside this repo, named wrong, or somewhere git would publish."""
    path = pathlib.Path(path).resolve()
    errors = []
    if path.suffix != ".docx":
        errors.append("the output must be a .docx")
    if path == REPO or REPO in path.parents:
        errors.append(f"{path.name} is inside the repo; letters are private and this repo is public")
    if draft != ("DRAFT" in path.name):
        errors.append("a draft preview needs DRAFT in its file name, and a final letter must not have it")
    if not path.parent.is_dir():
        return errors + [f"the folder {path.parent} does not exist"]
    # shortcut: REPO is this checkout only, so a path in another checkout of this repo passes if git ignores it; add a
    # git-common-dir test if that matters. A tracked file is "not ignored" to check-ignore, so one test covers tracked and unignored paths; if git itself
    # cannot run in a repo (dubious ownership) the path is refused, and only "not a git repository" lets it through
    try:
        r = subprocess.run(["git", "-C", str(path.parent), "check-ignore", "-q", "--", path.name], capture_output=True, text=True,
                           env={**os.environ, "LC_ALL": "C"})     # the "not a git repository" test reads English output
    except OSError:
        return errors + ["git could not run, so the path cannot be judged"]
    if r.returncode == 1:
        errors.append("the path is not git-ignored (or is tracked); a public repo could publish it")
    elif r.returncode not in (0, 1) and "not a git repository" not in r.stderr:
        errors.append(f"git could not judge the path: {r.stderr.strip()}")
    return errors


#### the document

def build_cover_letter(plan, output_path, draft=False):
    """write the DOCX and return the warnings, or raise PlanError and write nothing."""
    errors, warnings = check_plan(plan, draft)
    errors += check_output_path(output_path, draft)
    if errors:
        raise PlanError("; ".join(errors))
    layout = LAYOUT
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Inches(layout["page_in"][0]), Inches(layout["page_in"][1])
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Inches(layout["margin_in"])
    normal_style = document.styles["Normal"]
    normal_style.font.name = layout["font"]
    normal_style.font.size = Pt(layout["size_pt"])
    normal_style.paragraph_format.line_spacing = layout["line_spacing"]
    normal_style.paragraph_format.space_after = Pt(layout["space_after_pt"])

    def add(text, indent=False):
        """add one paragraph; an empty text makes the empty spacer paragraph the reference letters use."""
        p = document.add_paragraph(text)
        if indent:
            p.paragraph_format.first_line_indent = Inches(layout["first_line_indent_in"])

    add(plan["date"])
    for line in plan["recipient_lines"]:
        add(line)
    add("")
    add(plan["greeting"])
    for paragraph in plan["paragraphs"]:
        add(paragraph["text"], indent=True)
    add("")
    add(plan["closing"])
    add(plan["name"])
    if plan["contact_line"]:
        add(plan["contact_line"])
    document.save(str(output_path))
    return warnings


#### command line

def main(argv=None):
    """read a plan, write the letter, print the warnings and return the exit code."""
    ap = argparse.ArgumentParser(description="write an approved cover letter plan as a one-page DOCX in the reference layout")
    ap.add_argument("plan", help="the plan, a JSON file")
    ap.add_argument("--out", help="the output .docx; default is the vault's Cover Letters/Altered folder")
    ap.add_argument("--draft", action="store_true", help="preview: allow unapproved paragraphs, require DRAFT in the file name")
    args = ap.parse_args(argv)
    try:
        plan = json.loads(pathlib.Path(args.plan).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        ap.error(f"cannot read the plan: {e}")
    out = args.out
    if not out:
        if not os.environ.get("JARVIS_DIR"):
            ap.error("--out is required when JARVIS_DIR is not set")
        name = pathlib.Path(args.plan).name.removesuffix(".json").removesuffix(".plan") + (" DRAFT" if args.draft else "")
        out = pathlib.Path(os.environ["JARVIS_DIR"]) / "20_Progress/Internship/Cover Letters/Altered" / f"{name}.docx"
    try:
        warnings = build_cover_letter(plan, out, draft=args.draft)
    except PlanError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 1
    except (ValueError, TypeError, AttributeError) as e:    # a plan with a wrong shape, such as words: "ab"
        print(f"REFUSED: the plan is malformed ({type(e).__name__}: {e})", file=sys.stderr)
        return 1
    print(f"Wrote {out}")
    for warning in warnings:
        print(f"warning: {warning}")
    print("page fit not verified: open the file in Word")
    return 0


if __name__ == "__main__":
    sys.exit(main())
