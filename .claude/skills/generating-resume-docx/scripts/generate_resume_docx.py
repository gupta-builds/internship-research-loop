"""
internship-research-loop: generating-resume-docx skill
Topic: turn one sourced, approved resume plan (JSON) and the bank (read from Main Resume.docx) into a
one-page Word resume in the layout of Main Resume.docx. No model call; it never chooses what the resume says.

Usage:
  python3 generate_resume_docx.py skeleton BANK.json --variant NAME --out PLAN.json
  python3 generate_resume_docx.py build PLAN.json [--draft] [--bank F] [--docx F] [--out F] [--overwrite]
Every line of a plan carries sources (bank:<id>, human:D<n> or repo:<command>:<date>) and a status.
A final build needs every line approved and approved_by (a person's name) and approved_on (a date).
A preview needs DRAFT in its file name and is the only file written before approval.
The shared output rules (dashes, approver, ranges, output path) live in docx_safety.py.
Exit 0 written, 1 refused, 2 a file could not be read or written.
"""
import argparse
import datetime
import json
import math
import pathlib
import re
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt, Twips

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import docx_safety as safety  # noqa: E402
import extract_resume_bank as ext  # noqa: E402

Refusal = safety.Refusal
REPO = HERE.parents[3]
APPROVED_FONTS = {"Times New Roman", "Arial", "Calibri", "Garamond", "Helvetica"}   # verify_docx.py reads this
ONE_PAGE_WORD_CEILING = 490                            # verify_docx.py reads this; Main Resume.docx holds 487
MAX_BULLETS = 12                                       # the owner's ceiling; Main Resume.docx holds 10 bullets and 5 project paragraphs
STATUSES = ("draft", "needs_input", "approved")
SOURCE_RE = re.compile(r"^(bank:\w[\w.]*|human:[DQ]\d{1,2}|repo:[^:\s][^:]*:\d{4}-\d{2}-\d{2})$")
SECTIONS = ("education", "skills", "experience", "projects", "certifications")

# measured on Main Resume.docx; sizes are points, spacing and positions are twips (20 to the point)
LAYOUT = {
    "page": (12240, 15840), "margin": 863, "font": "Times New Roman", "body_pt": 11,
    "name_pt": 20, "name_after": 50, "contact_after": 20,
    "heading_pt": 11.5, "heading_before": 130, "heading_after": 60,
    "right_tab": 10514, "entry_after": 20, "education_after": 20, "education_bold": False,
    "skills_after": 20, "bullet_after": 50, "project_after": 50, "project_left": 73, "cert_after": 0,
    "bullet": {"char": "\uf0b7", "font": "Symbol", "left": 793, "hanging": 360},    # the list the reference paragraphs use (a U+2022 list is also in its numbering part, unused)
    "spacer_after_name": True, "link_color": "0000FF",
    "link_text": "url",                               # a link prints its address; the reference prints a label
    "chars_per_em": 0.44, "line_height": 1.15,         # page-fit estimate only
}


#### the plan

MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december",
          "spring", "summer", "fall", "winter", "present")


def spaced_hyphen(match):
    """return a spaced ASCII hyphen as 'to' between two date words and as a comma elsewhere."""
    left, right = match.group(1), match.group(2)
    dated = lambda word: word[-1:].isdigit() or word[:1].isdigit() or word.strip("[]().,").lower() in MONTHS
    return f"{left} to {right}" if dated(left) and dated(right) else f"{left}, {right}"


def plain(text):
    """return text with each dash, arrow and middle dot the filter refuses mapped to plain words."""
    text = text.translate({0x2018: "'", 0x2019: "'", 0x201c: '"', 0x201d: '"'})          # curly quotes read as pasted text
    text = re.sub(r"(\S+)\s+-\s+(\S+)", spaced_hyphen, text)
    text = re.sub(r"\s*\u2014\s*", ", ", text)
    text = re.sub(r"\s+[\u2010-\u2013\u2212]\s+", " to ", text)         # a spaced dash between words or dates
    text = re.sub(r"(?<=\d)\s*[\u2012\u2013]\s*(?=\d)", " to ", text)   # 2024-2025
    text = re.sub(r"[\u2010-\u2013\u2212]", "-", text)                  # a joined dash between words
    text = re.sub(r"\s*[\u2192\u2190\u21d2]\s*", " to ", text)
    text = re.sub(r"\s*[\u00b7\u2219\u22c5]\s*", ", ", text)
    return re.sub(r"\s+", " ", text).strip()


def date_text(text):
    """return a date string in plain words, without the square brackets that wrap a whole date range (they read as a placeholder)."""
    text = plain(text)
    return text[1:-1].strip() if text.startswith("[") and text.endswith("]") else text


def unit(sources, **fields):
    """return a plan line: its fields, its sources and the status draft."""
    return {**fields, "sources": sources, "status": "draft"}


def skeleton(bank, variant):
    """return a plan that copies every bank line with plain punctuation, all unapproved, for the drafter to edit."""
    return {
        "variant": variant, "bank_sha256": bank["sha256"], "approved_by": None, "approved_on": None,
        "header": unit([f"bank:{bank['header']['id']}"]),
        "education": [unit([f"bank:{e['id']}"], text=plain(e["text"]), date=date_text(e["date"])) for e in bank["education"]],
        "skills": [unit([f"bank:{s['id']}"], label=s["label"], items=[plain(i) for i in s["items"]]) for s in bank["skills"]],
        "experience": [unit([f"bank:{e['id']}"], title=plain(e["title"]), dates=date_text(e["dates"]),
                            bullets=[unit([f"bank:{b['id']}"], text=plain(b["text"])) for b in e["bullets"]]) for e in bank["experience"]],
        "projects": [unit([f"bank:{p['id']}"], lead_in=plain(p["lead_in"]), text=plain(p["text"])) for p in bank["projects"]],
        "certifications": unit([f"bank:{bank['certifications']['id']}"], items=[plain(i) for i in bank["certifications"]["items"]]),
        "gaps": [], "skills_without_entry": [], "candidate_entries": [],
    }


def shape_errors(plan):
    """return the places where the plan is not the expected nesting of objects, lists and strings."""
    bad = []
    text = lambda v: isinstance(v, str)
    strings = lambda v: isinstance(v, list) and all(isinstance(i, str) for i in v)

    def check(node, where, **fields):
        """record where if a plan line lacks sources, a status or one of its fields."""
        ok = isinstance(node, dict) and strings(node.get("sources")) and text(node.get("status"))
        ok = ok and all(kind(node.get(key)) for key, kind in fields.items())
        if not ok:
            bad.append(where)
        return ok

    check(plan.get("header"), "header")
    for key, fields in (("education", {"text": text, "date": text}), ("skills", {"label": text, "items": strings}),
                        ("projects", {"lead_in": text, "text": text})):
        if not isinstance(plan.get(key), list):
            bad.append(key)
            continue
        for n, item in enumerate(plan[key], 1):
            check(item, f"{key} {n}", **fields)
    if not isinstance(plan.get("experience"), list):
        bad.append("experience")
    else:
        for n, entry in enumerate(plan["experience"], 1):
            if check(entry, f"experience {n}", title=text, dates=text) and not isinstance(entry.get("bullets"), list):
                bad.append(f"experience {n} bullets")
            elif isinstance(entry, dict) and isinstance(entry.get("bullets"), list):
                for m, bullet in enumerate(entry["bullets"], 1):
                    check(bullet, f"experience {n} bullet {m}", text=text)
    check(plan.get("certifications"), "certifications", items=strings)
    return [f"the plan is malformed at {where}" for where in bad]


def labelled_units(plan):
    """return (label, line) for every plan line that carries sources and a status, in page order."""
    out = [("header", plan["header"])]
    out += [(f"education {n}", e) for n, e in enumerate(plan["education"], 1)]
    out += [(f"skills {n}", s) for n, s in enumerate(plan["skills"], 1)]
    for n, entry in enumerate(plan["experience"], 1):
        out.append((f"experience {n}", entry))
        out += [(f"experience {n} bullet {m}", b) for m, b in enumerate(entry["bullets"], 1)]
    out += [(f"project {n}", p) for n, p in enumerate(plan["projects"], 1)]
    return out + [("certifications", plan["certifications"])]


def units(plan):
    """return the plan lines alone."""
    return [line for _, line in labelled_units(plan)]


def source_errors(label, sources, ids):
    """return the errors in one line's sources: none given, a bad shape, an impossible date or an id not in the bank."""
    if not sources:
        return [f"{label} has no sources"]
    out = []
    for source in sources:
        if not SOURCE_RE.match(source):
            out.append(f"{label} has source {source!r}, which is not bank:<id>, human:D<n> or repo:<command>:<date>")
        elif source.startswith("bank:") and source[5:] not in ids:
            out.append(f"{label} cites {source}, which is not in the bank")
        elif source.startswith("repo:"):
            try:
                datetime.date.fromisoformat(source.rsplit(":", 1)[1])
            except ValueError:
                out.append(f"{label} has source {source!r} with a date that does not exist")
    return out


#### rendering

def link_display(item):
    """return the text a contact item prints: a link prints its address without the scheme, per LAYOUT."""
    if item["url"] and LAYOUT["link_text"] == "url":
        return re.sub(r"^https?://", "", item["url"]).rstrip("/")
    return item["text"]


def contact_text(items):
    """return the printed text of one side of a contact line."""
    return " | ".join(link_display(item) for item in items)


def kept_runs(line, items, flat):
    """return the bank's [text, flags] runs for a plan line whose text is unchanged, else None (the line then gets the plain style)."""
    for source in line["sources"]:
        for item in items:
            runs = item.get("runs")
            if source == "bank:" + item["id"] and runs and "".join(text for text, _ in runs) == flat:
                return runs
    return None


def render(plan, bank):
    """return every paragraph of the resume in order: its kind, label, flat text, parts and the strings that need words."""
    head = bank["headings"]
    lines = [{"kind": "name", "label": "name", "text": bank["header"]["name"], "need": [bank["header"]["name"]]}]
    if LAYOUT["spacer_after_name"]:
        lines.append({"kind": "spacer", "label": "spacer", "text": "", "need": []})        # the reference has an empty paragraph under the name
    for n, line in enumerate(bank["header"]["lines"], 1):
        flat = contact_text(line["left"]) + ("\t" + contact_text(line["right"]) if line["right"] else "")
        lines.append({"kind": "contact", "label": f"contact line {n}", "text": flat, "left": line["left"], "right": line["right"], "need": [flat]})
    lines.append({"kind": "heading", "label": "heading education", "text": head["education"], "need": [head["education"]]})
    for n, e in enumerate(plan["education"], 1):
        flat = e["text"] + ("\t" + e["date"] if e["date"] else "")
        lines.append({"kind": "education", "label": f"education {n}", "text": flat, "body": e["text"], "date": e["date"], "need": [e["text"]],
                      "runs": kept_runs(e, bank["education"], e["text"])})
    lines.append({"kind": "heading", "label": "heading skills", "text": head["skills"], "need": [head["skills"]]})
    for n, s in enumerate(plan["skills"], 1):
        items = ", ".join(s["items"])
        lines.append({"kind": "skills", "label": f"skills {n}", "text": f"{s['label']}: {items}", "head": s["label"] + ": ", "body": items,
                      "need": [s["label"]] + s["items"]})
    lines.append({"kind": "heading", "label": "heading experience", "text": head["experience"], "need": [head["experience"]]})
    for n, e in enumerate(plan["experience"], 1):
        flat = e["title"] + ("\t" + e["dates"] if e["dates"] else "")
        lines.append({"kind": "entry", "label": f"experience {n}", "text": flat, "body": e["title"], "date": e["dates"], "need": [e["title"]]})
        for m, b in enumerate(e["bullets"], 1):
            lines.append({"kind": "bullet", "label": f"experience {n} bullet {m}", "text": b["text"], "body": b["text"], "need": [b["text"]]})
    lines.append({"kind": "heading", "label": "heading projects", "text": head["projects"], "need": [head["projects"]]})
    for n, p in enumerate(plan["projects"], 1):
        lines.append({"kind": "project", "label": f"project {n}", "text": f"{p['lead_in']}: {p['text']}", "head": p["lead_in"] + ":",
                      "body": " " + p["text"], "need": [p["lead_in"], p["text"]],
                      "runs": kept_runs(p, bank["projects"], f"{p['lead_in']}: {p['text']}")})
    lines.append({"kind": "heading", "label": "heading certifications", "text": head["certifications"], "need": [head["certifications"]]})
    certs = ", ".join(plan["certifications"]["items"])
    lines.append({"kind": "cert", "label": "certifications", "text": certs, "body": certs, "need": plan["certifications"]["items"] or [""]})
    return lines


def check_plan(plan, bank, draft):
    """return every break in a plan: shape, bank, sources, status, approver, ranges, text rules and size."""
    errors = shape_errors(plan)
    if errors:
        return errors
    if plan.get("bank_sha256") != bank["sha256"]:
        errors.append("the plan was made from a different bank (it is stale); run skeleton again and carry the edits over")
    ids = ext.bank_ids(bank)
    for label, line in labelled_units(plan):
        errors += source_errors(label, line["sources"], ids)
        status = line["status"]
        if status not in STATUSES:
            errors.append(f"{label} has status {status!r}, which is not one of {', '.join(STATUSES)}")
        elif status != "approved" and not draft:
            errors.append(f"{label} is {status}, not approved")
        for key, value in line.items():
            for text in [value] if isinstance(value, str) else value if key == "items" else []:
                if "\t" in text:
                    errors.append(f"{label} {key} holds a typed tab; the generator writes the real tab")
        if "words" in line:
            bad = safety.range_errors(label, line["words"], ONE_PAGE_WORD_CEILING)
            errors += bad
            if not bad and isinstance(line.get("text"), str) and not line["words"][0] <= safety.word_count(line["text"]) <= line["words"][1]:
                errors.append(f"{label} has {safety.word_count(line['text'])} words, outside its range {line['words']}")
    if not draft:
        errors += safety.approver_errors(plan.get("approved_by"), plan.get("approved_on"))
    lines = render(plan, bank)
    for line in lines:
        for text in line["need"]:
            errors += safety.line_errors(line["label"], text)
        errors += safety.dash_errors(line["label"], line["text"])
    words = sum(safety.word_count(line["text"]) for line in lines)
    if words > ONE_PAGE_WORD_CEILING:
        errors.append(f"the resume holds {words} words, over the ceiling of {ONE_PAGE_WORD_CEILING} words for one page")
    bullets = sum(line["kind"] == "bullet" for line in lines)
    if bullets > MAX_BULLETS:
        errors.append(f"the resume holds {bullets} bullets, over the ceiling of {MAX_BULLETS} bullets")
    return errors


def fit_warnings(lines):
    """return a warning when the estimated height passes the page; an estimate from character counts, never a refusal."""
    width = (LAYOUT["page"][0] - 2 * LAYOUT["margin"]) / 20                      # points
    height = (LAYOUT["page"][1] - 2 * LAYOUT["margin"]) / 20
    spacing = {"name": (0, LAYOUT["name_after"]), "contact": (0, LAYOUT["contact_after"]),
               "heading": (LAYOUT["heading_before"], LAYOUT["heading_after"]), "education": (0, LAYOUT["education_after"]),
               "skills": (0, LAYOUT["skills_after"]), "entry": (0, LAYOUT["entry_after"]), "bullet": (0, LAYOUT["bullet_after"]),
               "project": (0, LAYOUT["project_after"]), "cert": (0, LAYOUT["cert_after"]), "spacer": (0, LAYOUT["contact_after"])}
    total = 0.0
    for line in lines:
        size = {"name": LAYOUT["name_pt"], "heading": LAYOUT["heading_pt"]}.get(line["kind"], LAYOUT["body_pt"])
        room = width - {"bullet": LAYOUT["bullet"]["left"], "project": LAYOUT["project_left"]}.get(line["kind"], 0) / 20
        rows = max(1, math.ceil(len(line["text"].replace("\t", " ")) * size * LAYOUT["chars_per_em"] / room))
        total += rows * size * LAYOUT["line_height"] + sum(spacing[line["kind"]]) / 20
    if total > height:
        return [f"page fit: about {total:.0f} pt of text for {height:.0f} pt of page (an estimate); open the file in Word and count the pages"]
    return []


#### writing the DOCX

def add_run(par, text, size=None, bold=None, italic=None):
    """add a run in the layout font and size; a tab character becomes a real w:tab element."""
    run = par.add_run(text)
    run.font.name = LAYOUT["font"]
    run.font.size = Pt(size or LAYOUT["body_pt"])
    run.bold, run.italic = bold or None, italic or None                          # an absent flag, never an explicit "off"
    return run


def draw_runs(par, runs):
    """add the bank's runs, each bold, italic or plain as the reference line was."""
    for text, flags in runs:
        add_run(par, text, bold="b" in flags or None, italic="i" in flags or None)


def add_link(doc, par, url, text):
    """add a real hyperlink whose target is the url, unchanged, and whose visible text is text."""
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), doc.part.relate_to(url, RT.HYPERLINK, is_external=True))
    link.set(qn("w:history"), "1")
    run, props, fonts, color, size, under, t = (OxmlElement(tag) for tag in ("w:r", "w:rPr", "w:rFonts", "w:color", "w:sz", "w:u", "w:t"))
    for attr in ("w:ascii", "w:hAnsi"):
        fonts.set(qn(attr), LAYOUT["font"])
    color.set(qn("w:val"), LAYOUT["link_color"])
    size.set(qn("w:val"), str(int(LAYOUT["body_pt"] * 2)))
    under.set(qn("w:val"), "single")
    t.text = text
    props.extend([fonts, color, size, under])                                   # schema order: rFonts, color, sz, u
    run.extend([props, t])
    link.append(run)
    par._p.append(link)


def add_par(doc, before=0, after=0, align=None, tab=False, num_id=None, left=0):
    """add a paragraph with explicit spacing, an optional right tab stop, left indent and bullet list."""
    par = doc.add_paragraph()
    if num_id:                                         # numPr goes in first so python-docx puts spacing after it, in schema order
        par._p.get_or_add_pPr().append(parse_xml(f'<w:numPr {nsdecls("w")}><w:ilvl w:val="0"/><w:numId w:val="{num_id}"/></w:numPr>'))
    fmt = par.paragraph_format
    fmt.space_before, fmt.space_after = Twips(before), Twips(after)
    if align is not None:
        par.alignment = align
    if left:
        fmt.left_indent = Twips(left)
    if tab:
        fmt.tab_stops.add_tab_stop(Twips(LAYOUT["right_tab"]), WD_TAB_ALIGNMENT.RIGHT)
    return par


def add_bullet_list(doc):
    """write the bullet list definition into the numbering part and return its numId."""
    numbering = doc.part.numbering_part.element
    abstract_id = max([int(i) for i in numbering.xpath("w:abstractNum/@w:abstractNumId")] + [0]) + 1
    num_id = max([int(i) for i in numbering.xpath("w:num/@w:numId")] + [0]) + 1
    b = LAYOUT["bullet"]
    font = b["font"]
    abstract = parse_xml(
        f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{abstract_id}"><w:multiLevelType w:val="hybridMultilevel"/>'
        f'<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="{b["char"]}"/><w:lvlJc w:val="left"/>'
        f'<w:pPr><w:ind w:left="{b["left"]}" w:hanging="{b["hanging"]}"/></w:pPr>'
        f'<w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:hint="default"/></w:rPr></w:lvl></w:abstractNum>')
    first_num = numbering.find(qn("w:num"))            # every abstractNum comes before the first num
    if first_num is None:
        numbering.append(abstract)
    else:
        first_num.addprevious(abstract)
    num = parse_xml(f'<w:num {nsdecls("w")} w:numId="{num_id}"><w:abstractNumId w:val="{abstract_id}"/></w:num>')
    last_num = numbering.findall(qn("w:num"))
    (last_num[-1].addnext if last_num else numbering.append)(num)
    return num_id


def draw_items(doc, par, items):
    """write contact items into a paragraph, linking the ones that carry a url, with a bar between them."""
    for i, item in enumerate(items):
        if i:
            add_run(par, " | ")
        if item["url"]:
            add_link(doc, par, item["url"], link_display(item))
        else:
            add_run(par, item["text"])


def draw(doc, lines):
    """write the rendered paragraphs into the document."""
    num_id = add_bullet_list(doc)
    for line in lines:
        kind = line["kind"]
        if kind == "name":
            add_run(add_par(doc, after=LAYOUT["name_after"], align=WD_ALIGN_PARAGRAPH.CENTER), line["text"], LAYOUT["name_pt"], bold=True)
        elif kind == "spacer":
            add_par(doc, after=LAYOUT["contact_after"], tab=True)
        elif kind == "contact":
            par = add_par(doc, after=LAYOUT["contact_after"], tab=bool(line["right"]))
            draw_items(doc, par, line["left"])
            if line["right"]:
                add_run(par, "\t")
                draw_items(doc, par, line["right"])
        elif kind == "heading":
            add_run(add_par(doc, LAYOUT["heading_before"], LAYOUT["heading_after"]), line["text"], LAYOUT["heading_pt"], bold=True)
        elif kind in ("education", "entry"):
            par = add_par(doc, after=LAYOUT["education_after" if kind == "education" else "entry_after"], tab=bool(line["date"]))
            if line.get("runs"):
                draw_runs(par, line["runs"])
            else:
                add_run(par, line["body"], bold=LAYOUT["education_bold"] if kind == "education" else True)
            if line["date"]:
                add_run(par, "\t" + line["date"])
        elif kind == "skills":
            par = add_par(doc, after=LAYOUT["skills_after"])
            add_run(par, line["head"], italic=True)
            add_run(par, line["body"])
        elif kind == "bullet":
            add_run(add_par(doc, after=LAYOUT["bullet_after"], num_id=num_id), line["body"])
        elif kind == "project":
            par = add_par(doc, after=LAYOUT["project_after"], left=LAYOUT["project_left"])
            if line.get("runs"):
                draw_runs(par, line["runs"])
            else:
                add_run(par, line["head"], bold=True)
                add_run(par, line["body"])
        else:
            add_run(add_par(doc, after=LAYOUT["cert_after"]), line["body"])


def new_document():
    """return an empty document with the layout's page, margins and Normal style."""
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Twips(LAYOUT["page"][0]), Twips(LAYOUT["page"][1])
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Twips(LAYOUT["margin"])
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = LAYOUT["font"], Pt(LAYOUT["body_pt"])
    normal.paragraph_format.space_before = normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.0
    doc.core_properties.author = doc.core_properties.last_modified_by = ""    # the template names python-docx
    return doc


def build_resume(plan, bank, out, docx, draft=False, overwrite=False):
    """write the resume DOCX and return the page-fit warnings; raise Refusal, writing nothing, if any rule is broken."""
    if ext.stale(bank, docx):
        raise Refusal("the bank is stale: Main Resume.docx changed after it was read; run extract_resume_bank.py extract --refresh and make the plan again")
    errors = check_plan(plan, bank, draft)
    errors += safety.path_errors(out, REPO, ".docx", draft=draft, overwrite=overwrite)
    if errors:
        raise Refusal("; ".join(errors))
    lines = render(plan, bank)
    doc = new_document()
    draw(doc, lines)
    doc.save(str(pathlib.Path(out).resolve()))
    return fit_warnings(lines)


#### commands

def default_out(plan_path, draft):
    """return the output file next to the plan: NAME.plan.json becomes NAME.docx, or NAME DRAFT.docx for a preview."""
    name = plan_path.name[:-len(".plan.json")] if plan_path.name.endswith(".plan.json") else plan_path.stem
    return plan_path.with_name(f"{name} DRAFT.docx" if draft else f"{name}.docx")


def run_skeleton(args):
    """write a plan skeleton from a bank."""
    out = pathlib.Path(args.out)
    errors = safety.path_errors(out, REPO, ".json", draft=None, overwrite=args.overwrite)
    if errors:
        raise Refusal("; ".join(errors))
    plan = skeleton(ext.load_bank(args.bank), args.variant)
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out.name}: {len(units(plan))} lines, all draft; edit it, then build a DRAFT preview")
    return 0


def run_build(args):
    """build a resume from a plan."""
    plan_path = pathlib.Path(args.plan)
    plan = safety.load_plan(plan_path)
    folder = None if (args.bank and args.docx) else ext.resumes_dir()
    bank = ext.load_bank(args.bank or folder / "Main Resume.bank.json")
    docx = pathlib.Path(args.docx) if args.docx else folder / "Main Resume.docx"
    out = pathlib.Path(args.out) if args.out else default_out(plan_path, args.draft)
    warnings = build_resume(plan, bank, out, docx, draft=args.draft, overwrite=args.overwrite)
    words = sum(safety.word_count(line["text"]) for line in render(plan, bank))
    kinds = [line["kind"] for line in render(plan, bank)]
    print(f"wrote {out.name}: {words} words, {kinds.count('bullet')} bullets, {kinds.count('project')} project paragraphs")
    for warning in warnings:
        print(f"WARNING {warning}")
    if args.draft:
        print("DRAFT preview: not approved; nothing here may be sent")
    else:
        print("approved_by is a name the owner typed; the human act itself is recorded in the Applying note's stage")
    print("not verified: page count (open the file in Word), ATS parsing, whether Word reads the tabs as tabs")
    return 0


def main(argv=None):
    """run a command and return the exit code: 0 written, 1 refused, 2 a file could not be read or written."""
    ap = argparse.ArgumentParser(description="build a one-page resume DOCX from a sourced plan and the bank")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sk = sub.add_parser("skeleton", help="write a plan skeleton from the bank")
    sk.add_argument("bank", help="Main Resume.bank.json")
    sk.add_argument("--variant", default="main", help="a label for this tailoring")
    sk.add_argument("--out", required=True, help="the plan file, NAME.plan.json")
    sk.add_argument("--overwrite", action="store_true")
    bd = sub.add_parser("build", help="write the DOCX")
    bd.add_argument("plan", help="the plan file")
    bd.add_argument("--bank", help="the bank (default: the private folder)")
    bd.add_argument("--docx", help="Main Resume.docx, to refuse a stale bank (default: the private folder)")
    bd.add_argument("--out", help="the output file (default: next to the plan)")
    bd.add_argument("--draft", action="store_true", help="write a preview with DRAFT in its name; unapproved lines are allowed")
    bd.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    try:
        return run_skeleton(args) if args.cmd == "skeleton" else run_build(args)
    except (Refusal, RecursionError) as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 1
    except safety.Unreadable as e:
        print(f"CANNOT READ: {e}", file=sys.stderr)
        return 2
    except (KeyError, TypeError, AttributeError, IndexError) as e:
        print(f"REFUSED: the bank is malformed ({type(e).__name__}); run extract_resume_bank.py extract again", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"CANNOT WRITE: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
