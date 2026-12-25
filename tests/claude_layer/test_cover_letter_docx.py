"""Tests for .claude/skills/generating-cover-letter-docx/scripts/generate_cover_letter_docx.py.
Every plan here is synthetic (an invented student and an invented company); no real letter enters this public repo."""
import copy
import importlib.util
import json
import pathlib
import subprocess
import sys

import pytest
from docx import Document
from docx.shared import Inches, Pt

ROOT = pathlib.Path(__file__).resolve().parents[2]
GEN = ROOT / ".claude/skills/generating-cover-letter-docx/scripts/generate_cover_letter_docx.py"
VERIFY = ROOT / ".claude/skills/generating-resume-docx/scripts/verify_docx.py"
DELETE = object()                                      # marks a plan key to remove
spec = importlib.util.spec_from_file_location("generate_cover_letter_docx", GEN)
gen = importlib.util.module_from_spec(spec)
sys.modules["generate_cover_letter_docx"] = gen
spec.loader.exec_module(gen)


def paragraph(slot, n):
    """return one synthetic approved, sourced body paragraph of n words."""
    return {"slot": slot, "text": " ".join(["word"] * n), "words": [n - 5, n + 5],
            "sources": ["fact:F1", "resume:Example entry"], "status": "approved"}


def synthetic_plan():
    """return an approved four-paragraph plan of 320 body words for an invented student and company."""
    return {"date": "January 5, 2027", "recipient_lines": ["Hiring Team", "Northwind Robotics"],
            "greeting": "Dear Northwind Robotics Hiring Team,",
            "paragraphs": [paragraph(s, 80) for s in ("hook", "connection", "evidence", "gaps_close")],
            "closing": "Sincerely,", "name": "Sam Rivera",
            "contact_line": "612-555-0100 | sam.rivera@example.edu | github.com/srivera-example",
            "approved_by": "Sam Rivera"}


def change(plan, path, value):
    """set (or delete, for DELETE) the plan value at a key path such as ("paragraphs", 1, "status")."""
    node = plan
    for step in path[:-1]:
        node = node[step]
    if value is DELETE:
        del node[path[-1]]
    else:
        node[path[-1]] = value


def test_letter_renders_the_reference_layout(tmp_path):
    """a wrong page size, margin, font, spacing, indent, spacer or header fails this layout check."""
    out = tmp_path / "letter.docx"
    assert gen.build_cover_letter(synthetic_plan(), str(out)) == []
    doc = Document(str(out))
    sec = doc.sections[0]
    assert (sec.page_width, sec.page_height) == (Inches(8.5), Inches(11))
    assert {sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin} == {Inches(1)}
    normal = doc.styles["Normal"]
    assert normal.font.name == "Times New Roman" and normal.font.size == Pt(12)
    assert normal.paragraph_format.line_spacing == pytest.approx(278 / 240)    # the reference letters' w:line is 278 twips
    assert normal.paragraph_format.space_after == Pt(8)
    paras = doc.paragraphs                             # date, 2 recipient lines, spacer, greeting, 4 body, spacer, closing, name, contact
    assert [i for i, p in enumerate(paras) if not p.text] == [3, 9]
    assert [i for i, p in enumerate(paras) if p.paragraph_format.first_line_indent == Inches(0.5)] == [5, 6, 7, 8]
    assert all(p.alignment is None and not p.runs[0].bold for p in paras if p.text)
    assert not doc.tables and not doc.inline_shapes
    assert all(s.header.is_linked_to_previous and s.footer.is_linked_to_previous for s in doc.sections)
    r = subprocess.run([sys.executable, str(VERIFY), str(out), "--kind", "cover"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


DASHED = "word \u2014 " + "word " * 78                  # 80 words, one em dash
CASES = [  # (key path, new value, draft preview, file name, expected error)
    (("approved_by",), "", False, "a.docx", "approved_by"),
    (("paragraphs", 1, "status"), "draft", False, "a.docx", "not approved"),
    (("paragraphs", 1, "status"), "needs_input", False, "a.docx", "not approved"),
    (("paragraphs", 2, "sources"), [], False, "a.docx", "no sources"),
    (("paragraphs", 2, "sources"), ["trust me"], False, "a.docx", "source"),
    (("paragraphs", 2, "sources"), ["url:https://example.com/careers"], False, "a.docx", "source"),
    (("paragraphs", 0), paragraph("hook", 170), False, "a.docx", "ceiling"),      # 410 body words, ceiling 400
    (("paragraphs", 0, "words"), [10, 20], False, "a.docx", "outside its range"),
    (("paragraphs", 0, "text"), DASHED, False, "a.docx", "dash"),
    (("greeting",), "Dear Team - hello,", False, "a.docx", "dash"),
    (("contact_line",), DELETE, False, "a.docx", "contact_line"),
    (("name",), "Sam Rivera", True, "a.docx", "DRAFT"),                          # a draft preview must be named DRAFT
    (("name",), "Sam Rivera", False, "a DRAFT.docx", "DRAFT"),                   # and a final file must not be
    (("paragraphs", 2, "sources"), [], True, "a DRAFT.docx", "no sources"),      # a draft preview still needs sources
    (("approved_by",), "", True, "a DRAFT.docx", None),                          # no approver is fine for a named draft preview
    (("paragraphs", 1, "status"), "draft", True, "a DRAFT.docx", None),          # a preview may hold a draft paragraph
    (("paragraphs", 1, "status"), "needs_input", True, "a DRAFT.docx", None),    # and a needs_input one
    (("paragraphs", 1, "status"), "yes", True, "a DRAFT.docx", "status"),        # but not an unknown status
    (("paragraphs", 1, "needs_input"), ["a question"], False, "a.docx", "needs_input"),   # approved with an open question
    (("paragraphs", 0, "words"), [90, 100], False, "a.docx", "outside its range"),        # the lower bound
    (("recipient_lines", 0), "Hiring \u2013 Team", False, "a.docx", "dash"),
    (("date",), "January 5 -- 2027", False, "a.docx", "dash"),
    (("name",), "Sam\u2011Rivera \u2212 Jr", False, "a.docx", "dash"),
    (("contact_line",), "612-555-0100 - sam.rivera@example.edu", False, "a.docx", "dash"),
    (("paragraphs", 2, "sources"), {"resume:x": 1}, False, "a.docx", "no sources"),       # a dict is not a list
    (("approved_by",), True, False, "a.docx", "approved_by"),                              # a marker must be a name
]


@pytest.mark.parametrize("path, value, draft, name, message", CASES)
def test_unsafe_plan_is_refused_and_only_a_named_draft_preview_skips_approval(tmp_path, path, value, draft, name, message):
    """a plan with no approver, an unapproved or unsourced paragraph, an over-long body or a dash is refused and writes nothing."""
    plan = copy.deepcopy(synthetic_plan())
    change(plan, path, value)
    out = tmp_path / name
    if message is None:
        gen.build_cover_letter(plan, str(out), draft=draft)
        assert out.is_file()
        return
    with pytest.raises(gen.PlanError, match=message):
        gen.build_cover_letter(plan, str(out), draft=draft)
    assert not out.exists()


def git(*args, cwd):
    """run git in cwd and fail the test if it fails."""
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def test_letter_is_written_only_outside_the_repo_and_only_to_an_ignored_path(tmp_path, monkeypatch, capsys):
    """a path inside this repo, in a repo without an ignore rule or on a tracked file is refused; main picks the ignored default."""
    plan = synthetic_plan()
    inside = ROOT / "docs" / "letter-guard-test.docx"
    try:
        with pytest.raises(gen.PlanError, match="inside the repo"):
            gen.build_cover_letter(plan, str(inside))
        assert not inside.exists()
    finally:
        inside.unlink(missing_ok=True)                 # a broken guard must not leave a file in the repo
    vault = tmp_path / "vault"
    (vault / "Altered").mkdir(parents=True)
    git("init", "-q", cwd=vault)
    with pytest.raises(gen.PlanError, match="not git-ignored"):
        gen.build_cover_letter(plan, str(vault / "Altered" / "a.docx"))
    (vault / ".gitignore").write_text("Altered/*\n", encoding="utf-8")
    tracked = vault / "Altered" / "tracked.docx"
    tracked.write_text("synthetic\n", encoding="utf-8")
    git("add", "-f", ".gitignore", "Altered/tracked.docx", cwd=vault)
    with pytest.raises(gen.PlanError, match="not git-ignored"):
        gen.build_cover_letter(plan, str(tracked))
    ok = vault / "Altered" / "new.docx"
    gen.build_cover_letter(plan, str(ok))
    assert ok.is_file()
    loose = tmp_path / "loose"
    loose.mkdir()
    gen.build_cover_letter(plan, str(loose / "b.docx"))      # no repo above it: nothing to publish
    assert (loose / "b.docx").is_file()
    #### main: the default output is the ignored Altered folder, a preview gets the DRAFT suffix, a malformed plan is refused
    home = tmp_path / "jarvis"
    altered = home / "20_Progress/Internship/Cover Letters/Altered"
    altered.mkdir(parents=True)
    git("init", "-q", cwd=home)
    (home / ".gitignore").write_text("20_Progress/Internship/Cover Letters/*\n", encoding="utf-8")
    monkeypatch.setenv("JARVIS_DIR", str(home))
    plan_file = tmp_path / "Role - Co.plan.json"
    plan_file.write_text(json.dumps({**plan, "approved_by": ""}), encoding="utf-8")
    assert gen.main([str(plan_file)]) == 1                   # no approver: nothing is written
    assert not list(altered.iterdir())
    assert gen.main([str(plan_file), "--draft"]) == 0
    assert (altered / "Role - Co DRAFT.docx").is_file()
    plan_file.write_text(json.dumps({**plan, "paragraphs": [{"slot": "x", "text": "t", "words": "ab"}]}), encoding="utf-8")
    assert gen.main([str(plan_file), "--draft"]) == 1
    assert "malformed" in capsys.readouterr().err
