"""Tests for the resume bank extractor and generator in .claude/skills/generating-resume-docx/scripts/.
Every DOCX, bank and plan here is built in the test for an invented student ("Test Person"); no real resume enters this public repo."""
import copy
import hashlib
import importlib.util
import json
import pathlib
import subprocess
import sys
import zipfile
from xml.sax.saxutils import escape

import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml.ns import nsmap
from docx.shared import Pt, Twips

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / ".claude/skills/generating-resume-docx/scripts"
sys.path.insert(0, str(SCRIPTS))                       # the generator and the extractor import docx_safety from their own folder


def load(name):
    """return a script of the skill as a module."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ext, gen = load("extract_resume_bank"), load("generate_resume_docx")
DELETE = object()                                      # marks a plan key to remove


#### a synthetic DOCX in the reference's shape: literal tabs inside w:t, links with labels, numbered bullets, bold lead-ins

def run(text, b=False, i=False):
    """return one WordprocessingML run."""
    props = ("<w:b/>" if b else "") + ("<w:i/>" if i else "")
    return f'<w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def para(*runs, bullet=False):
    """return one paragraph, numbered when bullet is set."""
    ppr = '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr></w:pPr>' if bullet else ""
    return f"<w:p>{ppr}{''.join(runs)}</w:p>"


def link(rid, label):
    """return a hyperlink whose label holds no URL text."""
    return f'<w:hyperlink r:id="{rid}"><w:r><w:t>{label}</w:t></w:r></w:hyperlink>'


def make_docx(path, extra="", project_bullet=False):
    """write an invented resume package (document.xml and its rels only) and return its path."""
    body = [para(run("Test Person", b=True)),
            para(run("12 Example Road, Sampletown, ST 00000\t"), link("rId1", "LinkedIn")),
            para(run("555-"), run("0100  \u00b7  test.person@example.edu\t"), link("rId2", "Portfolio"), run("  \u00b7  "), link("rId3", "GitHub")),
            para(run("EDUCATION", b=True)),
            para(run("Bachelor of Science, "), run("Computer Science", i=True), run(" at Example University\tExpected Spring 2030")),
            para(run("SKILLS", b=True)),
            para(run("Languages: ", i=True), run("Python, Go (generics, tooling), SQL")),
            para(run("Tools: ", i=True), run("Docker, Git")),
            para(run("EXPERIENCE", b=True)),
            para(run("Software Intern \u2014 Northwind Robotics, Sampletown, ST", b=True), run("\tJune \u2013 August 2029")),
            para(run("Built a queue service in Go for lab machines."), bullet=True),
            para(run("Cut a nightly build from 3 hours to 1 hour."), bullet=True),
            para(run("Student Ambassador \u2014 Example University", b=True), run("\tSeptember 2028 \u2013 May 2029")),
            para('<w:proofErr w:type="spellStart"/>', '<w:bookmarkStart w:id="0" w:name="b"/><w:bookmarkEnd w:id="0"/>',     # constructs Word writes into real files
                 '<w:r><w:lastRenderedPageBreak/><w:br w:type="page"/></w:r>', run("Led 12 campus tours."), bullet=True),
            para(run("PROJECTS", b=True)),
            para(run("Print Queue \u2014 Lab Tool: ", b=True), run("Idle machines wait while jobs queue", i=True), run(". "), run("Print Queue", b=True),
                 run(" hands jobs to idle machines, Kafka \u2192 Redis.")),
            para(run("Notes Bot: ", b=True), run("Notes are hard to search", i=True), run(". A small assistant answers from them."), bullet=project_bullet),
            para(run("CERTIFICATIONS", b=True)),
            para(run("Intro to Git (Example Learning)  \u00b7  Data Ethics (Example Institute)")), extra]
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    rel = '<Relationship Id="rId{n}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="{url}" TargetMode="External"/>'
    rels = "".join(rel.format(n=n, url=u) for n, u in enumerate(
        ("https://linkedin.example/in/testperson", "http://portfolio.example/", "https://github.example/testperson"), 1))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f'<w:document {ns}><w:body>{"".join(body)}</w:body></w:document>')
        z.writestr("word/_rels/document.xml.rels", f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>')
    return path


def valid_plan(bank):
    """return a fully approved plan skeleton for the bank."""
    plan = gen.skeleton(bank, "ai")
    for unit in gen.units(plan):
        unit["status"] = "approved"
    plan.update(approved_by="Test Person", approved_on="2026-12-14")
    return plan


def change(plan, path, value):
    """set (or delete, for DELETE) the plan value at a key path such as ("experience", 0, "bullets", 0, "text")."""
    node = plan
    for step in path[:-1]:
        node = node[step]
    if value is DELETE:
        del node[path[-1]]
    else:
        node[path[-1]] = value


def test_bank_round_trip_and_a_stale_bank_is_refused_everywhere(tmp_path):
    """extract, skeleton, generate and extract again keep every bullet and date; an edited DOCX makes the old bank stale for extract, check and the generator."""
    docx = make_docx(tmp_path / "Main Resume.docx")
    bank = ext.extract(docx)
    assert bank["sha256"] == hashlib.sha256(docx.read_bytes()).hexdigest() and bank["header"]["name"] == "Test Person"
    left_right = [(len(h["left"]), [i["url"] for i in h["right"]]) for h in bank["header"]["lines"]]
    assert [i["text"] for i in bank["header"]["lines"][1]["left"]] == ["555-0100", "test.person@example.edu"]     # one number in two Word runs
    assert left_right == [(1, ["https://linkedin.example/in/testperson"]), (2, ["http://portfolio.example/", "https://github.example/testperson"])]
    assert [(e["dates"], len(e["bullets"])) for e in bank["experience"]] == [("June \u2013 August 2029", 2), ("September 2028 \u2013 May 2029", 1)]
    assert bank["education"][0]["date"] == "Expected Spring 2030"             # the literal tab split the date off
    assert [s["items"] for s in bank["skills"]] == [["Python", "Go (generics, tooling)", "SQL"], ["Docker", "Git"]]
    assert [p["lead_in"] for p in bank["projects"]] == ["Print Queue \u2014 Lab Tool", "Notes Bot"]
    assert len(bank["certifications"]["items"]) == 2 and all(b["tags"] == [] for e in bank["experience"] for b in e["bullets"])
    assert ext.forbidden(docx) == {"em dash": [9, 12, 15], "en dash": [9, 12], "arrow": [15], "middle dot": [2, 18], "literal tab": [1, 2, 4, 9, 12]}
    out = tmp_path / "Main Resume.bank.json"
    assert ext.main(["extract", "--docx", str(docx), "--out", str(out)]) == 0
    first = out.read_bytes()
    assert ext.main(["extract", "--docx", str(docx), "--out", str(out)]) == 0 and out.read_bytes() == first   # deterministic, current
    plan = gen.skeleton(bank, "ai")
    draft = tmp_path / "Test DRAFT.docx"
    gen.build_resume(plan, bank, draft, docx, draft=True)
    again = ext.extract(draft)
    assert [b["text"] for e in again["experience"] for b in e["bullets"]] == [b["text"] for e in plan["experience"] for b in e["bullets"]]
    assert [e["dates"] for e in again["experience"]] == ["June to August 2029", "September 2028 to May 2029"]
    assert ext.main(["check", "--docx", str(docx), "--bank", str(out)]) == 0
    drops = (para(run("AWARDS", b=True)), '<w:p><w:fldSimple w:instr="X"><w:r><w:t>x</w:t></w:r></w:fldSimple></w:p>',
             "<w:sdt><w:sdtContent>" + para(run("hidden")) + "</w:sdtContent></w:sdt>",       # a content control holding a paragraph
             '<w:p><w:r><w:t>a</w:t><w:noBreakHyphen/><w:t>b</w:t></w:r></w:p>', '<w:p><w:r><w:t>a</w:t><w:br/><w:t>b</w:t></w:r></w:p>')
    for extra in drops:
        with pytest.raises(ext.Refusal):                                          # an unknown heading, or text the extractor would drop
            ext.extract(make_docx(tmp_path / "Odd.docx", extra=extra))
    with pytest.raises(ext.Refusal, match="projects section holds a bullet"):     # projects are plain paragraphs in the reference
        ext.extract(make_docx(tmp_path / "Odd.docx", project_bullet=True))
    (tmp_path / "bad.docx").write_text("not a zip", encoding="utf-8")
    deflated, enc = tmp_path / "deflated.docx", tmp_path / "enc.docx"
    with zipfile.ZipFile(make_docx(tmp_path / "Src.docx")) as src, zipfile.ZipFile(deflated, "w", zipfile.ZIP_DEFLATED) as z:
        for info in src.infolist():
            z.writestr(info.filename, src.read(info.filename))
    raw = bytearray(deflated.read_bytes())
    for i in range(60, 90):
        raw[i] ^= 0xFF                                                            # corrupt the compressed stream of the first member
    deflated.write_bytes(bytes(raw))
    marked = bytearray(make_docx(tmp_path / "Src2.docx").read_bytes())
    marked[marked.index(b"PK\x01\x02") + 8] |= 0x1                                # the first central directory entry is marked encrypted
    enc.write_bytes(bytes(marked))
    for bad in ("bad.docx", "deflated.docx", "enc.docx", "gone.docx"):
        assert ext.main(["extract", "--docx", str(tmp_path / bad), "--out", str(tmp_path / "x.json")]) == 2, bad
    assert ext.main(["check", "--docx", str(tmp_path / "gone.docx"), "--bank", str(out)]) == 2            # a missing file is unreadable, not refused
    assert ext.main(["check", "--docx", str(docx), "--bank", str(tmp_path / "gone.json")]) == 2
    make_docx(docx, extra=para(run("Extra line")))                           # Anant edits the DOCX
    assert ext.main(["check", "--docx", str(docx), "--bank", str(out)]) == 1
    assert ext.main(["extract", "--docx", str(docx), "--out", str(out)]) == 1 and out.read_bytes() == first
    with pytest.raises(gen.Refusal, match="stale"):
        gen.build_resume(plan, bank, tmp_path / "Again DRAFT.docx", docx, draft=True)
    assert ext.main(["extract", "--docx", str(docx), "--out", str(out), "--refresh"]) == 0
    assert out.read_bytes() != first and len(list(tmp_path.glob("Main Resume.bank.stale-*.json"))) == 1   # the old bank is kept, never deleted


def test_generated_resume_matches_the_reference_layout(tmp_path):
    """a wrong page, margin, font, size, heading spacing, tab, bullet list, bold lead-in, italic label, link or forbidden character fails here."""
    docx = make_docx(tmp_path / "Main Resume.docx")
    bank = ext.extract(docx)
    out = tmp_path / "Layout DRAFT.docx"
    assert gen.build_resume(gen.skeleton(bank, "ai"), bank, out, docx, draft=True) == []
    doc = Document(str(out))
    sec = doc.sections[0]
    assert (sec.page_width, sec.page_height) == (Twips(12240), Twips(15840))
    assert {sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin} == {Twips(863)}
    normal = doc.styles["Normal"]
    assert normal.font.name == "Times New Roman" and normal.font.size == Pt(11) and normal.paragraph_format.line_spacing == 1.0
    body = doc.element.body
    assert {r.xpath("string(w:rPr/w:rFonts/@w:ascii)") for r in body.xpath(".//w:r")} == {"Times New Roman"}      # every run, links included
    paras = doc.paragraphs
    assert [p.text for p in paras if p.text.isupper()] == ["EDUCATION", "SKILLS", "EXPERIENCE", "PROJECTS", "CERTIFICATIONS"]
    name = paras[0]
    spacer = paras[1]                                                           # the reference leaves one empty paragraph under the name
    assert spacer.text == "" and not spacer.runs and spacer.paragraph_format.space_after == Twips(20)
    assert [(t.position, t.alignment) for t in spacer.paragraph_format.tab_stops] == [(Twips(10514), WD_TAB_ALIGNMENT.RIGHT)]
    assert name.alignment == WD_ALIGN_PARAGRAPH.CENTER and name.runs[0].bold and name.runs[0].font.size == Pt(20)
    for p in (p for p in paras if p.text.isupper()):
        assert p.runs[0].bold and p.runs[0].font.size == Pt(11.5)
        assert (p.paragraph_format.space_before, p.paragraph_format.space_after) == (Twips(130), Twips(60))
    tabbed = [p for p in paras if p._p.xpath("./w:r/w:tab")]
    assert len(tabbed) == 5                                                    # two contact lines, education, two entry lines
    assert all([(t.position, t.alignment) for t in p.paragraph_format.tab_stops] == [(Twips(10514), WD_TAB_ALIGNMENT.RIGHT)] for p in tabbed)
    assert not [t for t in body.xpath(".//w:t") if "\t" in (t.text or "")]      # no literal tab in any w:t
    entry = tabbed[3]
    assert entry.runs[0].bold and not entry.runs[1].bold and entry.paragraph_format.space_after == Twips(20)
    assert not any(r.bold for r in tabbed[2].runs)                              # the education line has no bold
    numbering = doc.part.numbering_part.element
    bullets = [p for p in paras if p._p.xpath("./w:pPr/w:numPr")]
    num_ids = {p._p.xpath("string(./w:pPr/w:numPr/w:numId/@w:val)") for p in bullets}
    assert len(bullets) == 3 and len(num_ids) == 1                              # the three experience bullets; projects are plain paragraphs
    abstract = numbering.xpath(f'w:abstractNum[@w:abstractNumId=/w:numbering/w:num[@w:numId="{num_ids.pop()}"]/w:abstractNumId/@w:val]')[0]
    read = lambda path: abstract.xpath(path, namespaces=nsmap)                # a new abstractNum is a plain lxml element
    assert read("string(w:lvl/w:lvlText/@w:val)") == "\uf0b7" and read("string(w:lvl/w:rPr/w:rFonts/@w:ascii)") == "Symbol"
    assert read("string(w:lvl/w:pPr/w:ind/@w:left)") == "793" and read("string(w:lvl/w:pPr/w:ind/@w:hanging)") == "360"
    assert all(p.paragraph_format.space_after == Twips(50) and not p.style.name.startswith("List") for p in bullets)
    projects = paras[paras.index(next(p for p in paras if p.text == "PROJECTS")) + 1:-2]
    assert len(projects) == 2 and not any(p._p.xpath("./w:pPr/w:numPr") for p in projects)
    assert all(p.paragraph_format.left_indent == Twips(73) and p.paragraph_format.space_after == Twips(50) for p in projects)
    first, second = projects                                                  # the first changed under plain(), the second kept its runs
    assert [(r.text, bool(r.bold), bool(r.italic)) for r in first.runs] == [("Print Queue, Lab Tool:", True, False), (" Idle machines wait while jobs queue. Print Queue hands jobs to idle machines, Kafka to Redis.", False, False)]
    assert [(r.text, bool(r.bold), bool(r.italic)) for r in second.runs] == [("Notes Bot: ", True, False), ("Notes are hard to search", False, True), (". A small assistant answers from them.", False, False)]
    edu = tabbed[2].runs
    assert [(r.text, bool(r.italic)) for r in edu[:3]] == [("Bachelor of Science, ", False), ("Computer Science", True), (" at Example University", False)]
    labels = [p for p in paras if p.text.startswith(("Languages", "Tools"))]
    assert all(p.runs[0].italic and not p.runs[1].italic and p.paragraph_format.space_after == Twips(20) for p in labels)
    cert = paras[-1]
    assert cert.text == "Intro to Git (Example Learning), Data Ethics (Example Institute)" and cert.paragraph_format.space_after == 0
    links = [(h.url, h.text) for p in paras for h in p.hyperlinks]
    assert links == [("https://linkedin.example/in/testperson", "linkedin.example/in/testperson"),
                     ("http://portfolio.example/", "portfolio.example"), ("https://github.example/testperson", "github.example/testperson")]
    assert all(h.xpath("string(w:r/w:rPr/w:color/@w:val)") == "0000FF" and h.xpath("string(w:r/w:rPr/w:u/@w:val)") == "single" for h in body.xpath(".//w:hyperlink"))
    assert not body.xpath('.//w:b[@w:val="0"] | .//w:i[@w:val="0"]')           # a flag is absent, never switched off
    assert not doc.tables and not doc.inline_shapes and all(s.header.is_linked_to_previous and s.footer.is_linked_to_previous for s in doc.sections)
    assert not set("\u2014\u2013\u2192\u00b7") & set("\n".join(p.text for p in paras))
    r = subprocess.run([sys.executable, str(SCRIPTS / "verify_docx.py"), str(out), "--kind", "resume"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


@pytest.mark.parametrize("text, want", [
    ("Ambassador - Example University", "Ambassador, Example University"), ("[April 2031 - July 2032]", "[April 2031 to July 2032]"),
    ("[June - August 2031]", "[June to August 2031]"), ("Fall 2025 - Present", "Fall 2025 to Present"), ("555-010-0100", "555-010-0100"),
    ("Intern (Field) - Lab, Example University", "Intern (Field), Lab, Example University"), ("Built it \u2014 fast", "Built it, fast"),
    ("Professor Lee\u2019s group \u201cLab\u201d", "Professor Lee's group \"Lab\"")])
def test_plain_maps_a_spaced_hyphen_and_dashes_to_words(text, want):
    """a spaced hyphen between dates reads as 'to', between other words as a comma, and a joined hyphen stays."""
    assert gen.plain(text) == want
    assert gen.safety.dash_errors("line", gen.plain(text)) == []


@pytest.mark.parametrize("text, want", [("[June - August 2031]", "June to August 2031"), ("[April 2031 \u2013 July 2032]", "April 2031 to July 2032"),
                                        ("Expected Spring 2030", "Expected Spring 2030"), ("[Spring 2025", "[Spring 2025"), ("", "")])
def test_date_text_drops_the_brackets_that_wrap_a_whole_range(text, want):
    """a bracketed date range prints without brackets (the humanizer blocks them as a placeholder); a lone bracket is left for the checks."""
    assert gen.date_text(text) == want


def test_a_run_switched_off_carries_no_bold_or_italic_element():
    """bold=False and italic=False leave the run without a w:b or w:i element, as the reference's plain runs are."""
    par = gen.add_par(gen.new_document())
    gen.add_run(par, "plain", bold=False, italic=False)
    gen.add_run(par, "marked", bold=True, italic=True)
    first, second = par._p.xpath("./w:r")
    assert not first.xpath(".//w:b | .//w:i") and second.xpath(".//w:b") and second.xpath(".//w:i")


def test_an_edited_education_line_falls_back_to_the_plain_style(tmp_path):
    """a plan line whose text differs from the bank loses the bank's runs and prints with no bold and no italic, as the reference's education line does."""
    docx = make_docx(tmp_path / "Main Resume.docx")
    bank = ext.extract(docx)
    plan = gen.skeleton(bank, "ai")
    plan["education"][0]["text"] = "Bachelor of Science, Computer Science at Example University, edited"
    out = tmp_path / "Edited DRAFT.docx"
    gen.build_resume(plan, bank, out, docx, draft=True)
    line = next(p for p in Document(str(out)).paragraphs if p.text.startswith("Bachelor of Science"))
    assert [(r.text, bool(r.bold), bool(r.italic)) for r in line.runs][0] == ("Bachelor of Science, Computer Science at Example University, edited", False, False)


def pad(plan, bank, words):
    """pad the first bullet so the whole resume holds exactly this many words."""
    now = sum(gen.safety.word_count(line["text"]) for line in gen.render(plan, bank))
    first = plan["experience"][0]["bullets"][0]
    first["text"] += " word" * (words - now)


def add_bullets(plan, total):
    """add short copies of the first bullet until the plan holds this many bullets."""
    entry = plan["experience"][0]
    while sum(len(e["bullets"]) for e in plan["experience"]) < total:
        entry["bullets"].append(copy.deepcopy(entry["bullets"][0]) | {"text": "Did one task."})


def setting(path, value):
    """return a mutator that sets one plan path."""
    return lambda plan, bank: change(plan, path, value)


BULLET = ("experience", 0, "bullets", 0)
CASES = [  # (mutator, draft preview, expected message, or None when the build must succeed)
    (setting(BULLET + ("sources",), []), False, "sources"),
    (setting(BULLET + ("sources",), ["fact:x"]), False, "source"),
    (setting(BULLET + ("sources",), ["bank:"]), False, "source"),
    (setting(BULLET + ("sources",), ["bank:exp.9.b9"]), False, "not in the bank"),
    (setting(BULLET + ("sources",), ["human:x"]), False, "source"),
    (setting(BULLET + ("sources",), ["repo:git log:2026"]), False, "source"),
    (setting(BULLET + ("sources",), ["human:D5", "repo:git log origin/master:2026-12-14"]), False, None),
    (setting(BULLET + ("status",), "draft"), False, "not approved"),
    (setting(BULLET + ("status",), "needs_input"), False, "not approved"),
    (setting(BULLET + ("status",), "draft"), True, None),
    (setting(BULLET + ("status",), "needs_input"), True, None),
    (setting(BULLET + ("status",), "yes"), True, "status"),
    (setting(("approved_by",), ""), False, "approved_by"),
    (setting(("approved_by",), "Claude"), False, "approved_by"),
    (setting(("approved_by",), True), False, "approved_by"),
    (setting(("approved_by",), DELETE), False, "approved_by"),
    (setting(("approved_on",), "tomorrow"), False, "approved_on"),
    (setting(("approved_by",), DELETE), True, None),
    (setting(BULLET + ("words",), [0, 99999]), False, "range"),
    (setting(BULLET + ("text",), "\u200b \u200b"), False, "no visible words"),
    (setting(BULLET + ("text",), "   "), False, "no visible words"),
    (setting(BULLET + ("words",), [1, 2]), False, "outside its range"),
    (setting(BULLET + ("words",), [1, 99]), False, None),
    (setting(("bank_sha256",), "0" * 64), False, "stale"),
    (setting(("education",), "not a list"), False, "malformed"),
    (setting(BULLET + ("text",), 7), False, "malformed"),
    (lambda plan, bank: pad(plan, bank, 490), False, None),                          # the ceiling itself is allowed
    (lambda plan, bank: pad(plan, bank, 491), False, "ceiling"),
    (lambda plan, bank: add_bullets(plan, 12), False, None),
    (lambda plan, bank: add_bullets(plan, 13), False, "bullets"),
] + [(setting(BULLET + ("text",), text), False, "dash") for text in (
    "Built it \u2014 fast", "Built 2024 \u2013 2025", "Built - fast", "- Built it", "-", "Built\uff0dfast", "Built\ufe58fast", "Built\u058afast",
    "Built a -- b", "Built\ufe31fast")] + [(setting(BULLET + ("text",), text), False, "control")
    for text in ("Built a\x01thing", "Built " + chr(0xD800) + " x", "Built a\nthing")] + [
    (setting(BULLET + ("text",), "Built\tthing"), False, "typed tab"), (setting(("education", 0, "date"), "Spring\t2030"), False, "typed tab"),
] + [(setting(BULLET + ("text",), text), False, what) for text, what in (
    ("Built it \u2192 fast", "arrow"), ("Built \u00b7 fast", "middle dot"))] + [
    (setting(("education", 0, "text"), "Example \u2014 University"), False, "dash"),
    (setting(("certifications", "items", 0), "Git \u00b7 Basics"), False, "middle dot"),
    (setting(BULLET + ("text",), "See https://example.com/a--b for state-of-the-art work."), False, None)]


@pytest.mark.parametrize("mutate, draft, message", CASES)
def test_unsafe_plan_is_refused_and_writes_nothing(tmp_path, mutate, draft, message):
    """a plan with a bad source, status, approver, range, line, dash or size is refused and writes nothing; only a named draft preview skips approval."""
    docx = make_docx(tmp_path / "Main Resume.docx")
    bank = ext.extract(docx)
    plan = valid_plan(bank)
    mutate(plan, bank)
    out = tmp_path / ("a DRAFT.docx" if draft else "a.docx")
    if message is None:
        gen.build_resume(plan, bank, out, docx, draft=draft)
        assert out.is_file()
        return
    with pytest.raises(gen.Refusal, match=message):
        gen.build_resume(plan, bank, out, docx, draft=draft)
    assert not out.exists()


def git(*args, cwd):
    """run git in cwd and fail the test if it fails."""
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def test_resume_is_written_only_where_the_shared_guard_allows_and_main_never_raises(tmp_path, monkeypatch, capsys):
    """a path inside this repo, a directory, a nested plan or an existing file is refused with an exit code; the default is the ignored Altered folder."""
    docx = make_docx(tmp_path / "Main Resume.docx")
    bank = ext.extract(docx)
    plan = valid_plan(bank)
    mine = tmp_path / "mine"                                                    # a stand-in for this repo, so a broken guard cannot write into the real one
    (mine / "docs").mkdir(parents=True)
    git("init", "-q", cwd=mine)
    monkeypatch.setattr(gen, "REPO", mine)
    with pytest.raises(gen.Refusal, match="this repo"):
        gen.build_resume(plan, bank, mine / "docs" / "resume-guard-test.docx", docx)
    assert not (mine / "docs" / "resume-guard-test.docx").exists()
    home = tmp_path / "jarvis"                                                  # a throwaway vault with the real ignore rule
    resumes = home / "20_Progress/Internship/Resumes"
    (resumes / "Altered").mkdir(parents=True)
    git("init", "-q", cwd=home)
    (home / ".gitignore").write_text("20_Progress/Internship/Resumes/\n", encoding="utf-8")
    monkeypatch.setenv("JARVIS_DIR", str(home))
    make_docx(resumes / "Main Resume.docx")
    assert ext.main(["extract"]) == 0 and (resumes / "Main Resume.bank.json").is_file()
    plan_file = resumes / "Altered" / "Role - Co.plan.json"
    assert gen.main(["skeleton", str(resumes / "Main Resume.bank.json"), "--variant", "ai", "--out", str(plan_file)]) == 0
    assert gen.main(["build", str(plan_file), "--draft"]) == 0 and (resumes / "Altered" / "Role - Co DRAFT.docx").is_file()
    assert "3 bullets, 2 project paragraphs" in capsys.readouterr().out         # project paragraphs are not bullets
    assert gen.main(["build", str(plan_file), "--draft"]) == 1 and "exists" in capsys.readouterr().err   # no silent overwrite
    assert gen.main(["build", str(plan_file), "--draft", "--overwrite"]) == 0
    assert gen.main(["build", str(plan_file)]) == 1                                  # a skeleton is unapproved
    assert gen.main(["build", str(tmp_path / "nope.plan.json"), "--draft"]) == 2         # a missing plan is unreadable, not refused
    assert gen.main(["build", str(plan_file), "--draft", "--out", str(resumes / "Altered")]) == 1      # a directory
    assert "directory" in capsys.readouterr().err
    plan_file.write_text("[" * 200000 + "]" * 200000, encoding="utf-8")
    assert gen.main(["build", str(plan_file), "--draft"]) == 1 and "REFUSED" in capsys.readouterr().err
    plan_file.write_text(json.dumps({"variant": "ai"}), encoding="utf-8")
    assert gen.main(["build", str(plan_file), "--draft", "--overwrite"]) == 1 and "malformed" in capsys.readouterr().err
    assert gen.main(["skeleton", str(resumes / "Main Resume.bank.json"), "--variant", "ai", "--out", str(mine / "docs" / "p.plan.json")]) == 1
    broken = json.loads((resumes / "Main Resume.bank.json").read_text(encoding="utf-8"))
    broken["header"] = []                                                           # right keys, wrong shape
    (resumes / "Broken.bank.json").write_text(json.dumps(broken), encoding="utf-8")
    capsys.readouterr()
    assert gen.main(["skeleton", str(resumes / "Broken.bank.json"), "--variant", "ai", "--out", str(resumes / "Altered" / "x.plan.json")]) == 1
    assert "malformed" in capsys.readouterr().err
    assert not (mine / "docs" / "p.plan.json").exists()
