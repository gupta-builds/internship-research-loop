"""
internship-research-loop: generating-resume-docx skill
Topic: read Main Resume.docx into the bank, a deterministic JSON copy that a resume plan cites by id.
No model call. Nothing from the resume is printed: counts and paragraph numbers only.

Usage:
  python3 extract_resume_bank.py extract [--docx FILE] [--out FILE] [--refresh]
  python3 extract_resume_bank.py check [--docx FILE] [--bank FILE]
Defaults are Main Resume.docx and Main Resume.bank.json in $JARVIS_DIR/20_Progress/Internship/Resumes.
extract refuses to replace a stale bank unless --refresh, and then keeps the old one beside it.
Exit 0 done, 1 refused, 2 the DOCX cannot be read.
"""
import argparse
import hashlib
import io
import json
import os
import pathlib
import re
import sys
import zipfile
import zlib
from xml.etree import ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import docx_safety as safety  # noqa: E402

Refusal = safety.Refusal
REPO = HERE.parents[3]
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
HEADINGS = {"EDUCATION": "education", "SKILLS": "skills", "TECHNICAL SKILLS": "skills", "EXPERIENCE": "experience",
            "WORK EXPERIENCE": "experience", "PROJECTS": "projects", "CERTIFICATIONS": "certifications"}
BANK_KEYS = ("sha256", "headings", "header", "education", "skills", "experience", "projects", "certifications")
FORBIDDEN = {"em dash": re.compile("\u2014"), "en dash": re.compile("\u2013"), "arrow": safety.ARROWS,
             "middle dot": safety.MIDDLE_DOTS, "literal tab": re.compile("\t")}


Unreadable = safety.Unreadable
RUN_KEEP = (W + "rPr", W + "t", W + "tab", W + "lastRenderedPageBreak")   # every other run child could carry text or a symbol


#### reading the package

def squash(text):
    """return text with every run of whitespace turned into one space."""
    return re.sub(r"\s+", " ", text).strip()


def sha256_of(path):
    """return the sha256 of a file, or raise Unreadable if it cannot be read."""
    return hashlib.sha256(read_bytes(path)).hexdigest()


def package(data):
    """return (document root, {relationship id: link target}) from the bytes of a DOCX."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            root = ET.fromstring(z.read("word/document.xml"))
            names = z.namelist()
            rels_root = ET.fromstring(z.read("word/_rels/document.xml.rels")) if "word/_rels/document.xml.rels" in names else None
    except (zipfile.BadZipFile, zipfile.LargeZipFile, KeyError, ET.ParseError, zlib.error, RuntimeError, EOFError, NotImplementedError) as e:
        raise Unreadable(f"not a readable DOCX: {type(e).__name__}") from e
    rels = {}
    if rels_root is not None:
        for rel in rels_root.findall(REL + "Relationship"):
            if rel.get("Type", "").endswith("/hyperlink"):
                rels[rel.get("Id")] = rel.get("Target")
    return root, rels


def read_bytes(path):
    """return the bytes of a file, or raise Unreadable."""
    try:
        return pathlib.Path(path).read_bytes()
    except OSError as e:
        raise Unreadable(f"cannot read {pathlib.Path(path).name}: {e.strerror}") from e


def switched_on(rpr, tag):
    """return True if a run property element turns a flag such as w:b on."""
    flag = rpr.find(W + tag) if rpr is not None else None
    return flag is not None and flag.get(W + "val", "true") not in ("0", "false", "off")


def run_piece(run, n):
    """return one text piece from a w:r: its text (a tab as a tab), its w:t text, bold and italic; refuse a child it would drop."""
    text, raw = [], []
    for child in run:
        if child.tag == W + "t":
            text.append(child.text or "")
            raw.append(child.text or "")
        elif child.tag == W + "tab":
            text.append("\t")                          # a real tab element reads the same as a tab typed into w:t
        elif child.tag not in RUN_KEEP and not (child.tag == W + "br" and child.get(W + "type") == "page"):
            raise Refusal(f"paragraph {n} holds a run element the extractor does not read ({child.tag.split('}')[-1]})")
    rpr = run.find(W + "rPr")
    return {"text": "".join(text), "raw": "".join(raw), "bold": switched_on(rpr, "b"), "italic": switched_on(rpr, "i"), "url": None}


def read_paragraph(p, rels, n):
    """return a paragraph as pieces plus a bullet flag; refuse if any w:t text would be dropped."""
    pieces = []
    for child in p:
        if child.tag == W + "r":
            pieces.append(run_piece(child, n))
        elif child.tag == W + "hyperlink":
            runs = [run_piece(r, n) for r in child.findall(W + "r")]
            if runs:
                pieces.append({"text": "".join(r["text"] for r in runs), "raw": "".join(r["raw"] for r in runs),
                               "bold": runs[0]["bold"], "italic": runs[0]["italic"], "url": rels.get(child.get(R + "id"))})
    if "".join(piece["raw"] for piece in pieces) != "".join(t.text or "" for t in p.iter(W + "t")):
        raise Refusal(f"paragraph {n} holds text the extractor does not read (a field, smart tag, tracked change, content control or text box)")
    num = p.find(f"{W}pPr/{W}numPr/{W}numId")
    return {"pieces": pieces, "bullet": num is not None and num.get(W + "val") != "0"}


def joined(pieces):
    """return the text of some pieces."""
    return "".join(piece["text"] for piece in pieces)


def split_at_tab(pieces):
    """return (pieces before the first tab, pieces after it or None when there is no tab)."""
    left = []
    for n, piece in enumerate(pieces):
        if "\t" in piece["text"]:
            head, _, tail = piece["text"].partition("\t")
            return left + [{**piece, "text": head}], [{**piece, "text": tail}] + pieces[n + 1:]
        left.append(piece)
    return left, None


def split_top(text):
    """return the comma-separated parts of a text, ignoring commas inside brackets."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return [squash(p) for p in parts if squash(p)]


def contact_items(pieces):
    """return the {text, url} items of one side of a contact line, split on tabs and middle dots."""
    items, plain = [], ""
    for piece in pieces:
        if piece["url"]:
            items += [{"text": squash(part), "url": None} for part in re.split("[\t\\u00b7]", plain) if squash(part)]
            plain = ""
            items.append({"text": squash(piece["text"]), "url": piece["url"]})
        else:
            plain += piece["text"]                                          # one phone number can sit in two Word runs
    items += [{"text": squash(part), "url": None} for part in re.split("[\t\\u00b7]", plain) if squash(part)]
    return items


#### the sections

def is_heading(par):
    """return True for a bold, all-capitals line that is not a bullet."""
    text = squash(joined(par["pieces"]))
    lead = next((p for p in par["pieces"] if p["text"].strip()), None)
    return bool(lead and lead["bold"] and not par["bullet"] and re.search("[A-Z]", text) and text == text.upper())


def split_sections(paras):
    """return (name, contact paragraphs, {key: paragraphs}, {key: heading text}) or raise Refusal."""
    if not paras or not squash(joined(paras[0]["pieces"])):
        raise Refusal("the first paragraph must hold the name")
    contact, groups, headings, current = [], {}, {}, None
    for n, par in enumerate(paras[1:], 1):
        text = squash(joined(par["pieces"]))
        if not text:
            continue
        if is_heading(par):
            key = HEADINGS.get(text)
            if key is None or key in groups:
                raise Refusal(f"paragraph {n} is a section heading the extractor does not know, or a second one of a kind")
            groups[key], headings[key], current = [], text, key
        elif current is None:
            contact.append(par)
        else:
            groups[current].append(par)
    missing = sorted(set(HEADINGS.values()) - set(groups))
    if missing:
        raise Refusal(f"the DOCX has no {', '.join(missing)} section")
    return squash(joined(paras[0]["pieces"])), contact, groups, headings


def runs_of(pieces):
    """return [text, flags] runs ("", "b", "i" or "bi") whose texts join to squash(joined(pieces)), so inline emphasis survives."""
    out = []
    for piece in pieces:
        text = re.sub(r"\s+", " ", piece["text"])
        flags = ("b" if piece["bold"] else "") + ("i" if piece["italic"] else "")
        if out and out[-1][0].endswith(" ") and text.startswith(" "):
            text = text[1:]                                                  # one space across a run boundary, as squash does
        if not text:
            continue
        if out and out[-1][1] == flags:
            out[-1][0] += text
        else:
            out.append([text, flags])
    if out:
        out[0][0] = out[0][0].lstrip()
        out[-1][0] = out[-1][0].rstrip()
    out = [run for run in out if run[0]]
    return out if "".join(run[0] for run in out) == squash(joined(pieces)) else [[squash(joined(pieces)), ""]]


def no_bullets(pars, key):
    """refuse a bullet in a section that holds none."""
    if any(par["bullet"] for par in pars):
        raise Refusal(f"the {key} section holds a bullet, which the extractor does not read there")


def read_education(pars):
    """return one {id, text, date} per education paragraph."""
    no_bullets(pars, "education")
    out = []
    for n, par in enumerate(pars, 1):
        left, right = split_at_tab(par["pieces"])
        out.append({"id": f"edu.{n}", "text": squash(joined(left)), "date": squash(joined(right)) if right else "", "runs": runs_of(left)})
    return out


def read_skills(pars):
    """return one {id, label, items} per skills paragraph; the label is the italic lead-in before a colon."""
    no_bullets(pars, "skills")
    out = []
    for n, par in enumerate(pars, 1):
        first = par["pieces"][0]
        label, colon, tail = first["text"].partition(":")
        if not (first["italic"] and colon and label.strip()):
            raise Refusal(f"skills paragraph {n} has no italic label ending in a colon")
        out.append({"id": f"skills.{n}", "label": squash(label), "items": split_top(tail + joined(par["pieces"][1:]))})
    return out


def read_experience(pars):
    """return the entries, each {id, title, dates, bullets}; a line with a tab starts an entry."""
    out = []
    for par in pars:
        if par["bullet"]:
            if not out:
                raise Refusal("an experience bullet comes before any entry line")
            entry = out[-1]
            entry["bullets"].append({"id": f"{entry['id']}.b{len(entry['bullets']) + 1}", "text": squash(joined(par["pieces"])), "tags": []})
        else:
            left, right = split_at_tab(par["pieces"])
            out.append({"id": f"exp.{len(out) + 1}", "title": squash(joined(left)), "dates": squash(joined(right)) if right else "", "bullets": []})
    return out


def read_projects(pars):
    """return one {id, lead_in, text, tags, runs} per project paragraph; the lead-in is the bold start of the paragraph."""
    no_bullets(pars, "projects")
    out = []
    for n, par in enumerate(pars, 1):
        pieces = par["pieces"]
        bold = 0
        while bold < len(pieces) and (pieces[bold]["bold"] or not pieces[bold]["text"].strip()):
            bold += 1
        out.append({"id": f"proj.{n}", "lead_in": squash(joined(pieces[:bold])).rstrip(":").strip(),
                    "text": squash(joined(pieces[bold:])), "tags": [], "runs": runs_of(pieces)})
    return out


def read_certifications(pars):
    """return {id, items}: the paragraphs joined, split on middle dots, or on commas when there is no dot."""
    no_bullets(pars, "certifications")
    text = squash(" ".join(joined(par["pieces"]) for par in pars))
    items = [squash(i) for i in text.split("\u00b7") if squash(i)] if "\u00b7" in text else split_top(text)
    return {"id": "cert", "items": items}


def extract(docx):
    """return the bank for a DOCX: a dict that depends on nothing but the file's bytes."""
    data = read_bytes(docx)
    root, rels = package(data)
    body = root.find(W + "body")
    if body is None or any(child.tag not in (W + "p", W + "sectPr") for child in body):
        raise Refusal("the DOCX body holds an element other than a paragraph (a table, content control, bookmark or tracked change), which the extractor does not read")
    paras = [read_paragraph(p, rels, n) for n, p in enumerate(body.findall(W + "p"))]
    name, contact, groups, headings = split_sections(paras)
    lines = []
    for par in contact:
        left, right = split_at_tab(par["pieces"])
        lines.append({"left": contact_items(left), "right": contact_items(right or [])})
    return {"schema": 1, "source": pathlib.Path(docx).name, "sha256": hashlib.sha256(data).hexdigest(), "headings": headings,
            "header": {"id": "header", "name": name, "lines": lines}, "education": read_education(groups["education"]),
            "skills": read_skills(groups["skills"]), "experience": read_experience(groups["experience"]),
            "projects": read_projects(groups["projects"]), "certifications": read_certifications(groups["certifications"])}


def forbidden(docx):
    """return {character kind: [paragraph numbers]} for the dashes, arrows, dots and tabs typed into w:t text."""
    root, _ = package(read_bytes(docx))
    found = {}
    for n, p in enumerate(root.find(W + "body").findall(W + "p")):
        text = "".join(t.text or "" for t in p.iter(W + "t"))
        for name, pattern in FORBIDDEN.items():
            if pattern.search(text):
                found.setdefault(name, []).append(n)
    return found


#### the bank file

def bank_ids(bank):
    """return every id a plan may cite as bank:<id>."""
    ids = {bank["header"]["id"], bank["certifications"]["id"]}
    ids.update(item["id"] for key in ("education", "skills", "projects") for item in bank[key])
    for entry in bank["experience"]:
        ids.add(entry["id"])
        ids.update(b["id"] for b in entry["bullets"])
    return ids


def load_bank(path):
    """return a bank read from a file, or raise Refusal."""
    try:
        bank = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise Unreadable(f"cannot read the bank {pathlib.Path(path).name}: {e.strerror}") from e
    except (ValueError, RecursionError) as e:
        raise Refusal(f"cannot read the bank {pathlib.Path(path).name}: {type(e).__name__}") from e
    if not isinstance(bank, dict) or not all(key in bank for key in BANK_KEYS):
        raise Refusal("the bank is malformed; run extract again")
    return bank


def stale(bank, docx):
    """return True if the DOCX is not the one the bank was read from."""
    return bank.get("sha256") != sha256_of(docx)


def resumes_dir():
    """return the private resume folder under $JARVIS_DIR."""
    home = os.environ.get("JARVIS_DIR")
    if not home:
        raise Refusal("JARVIS_DIR is not set; pass the file paths as flags")
    return pathlib.Path(home) / "20_Progress" / "Internship" / "Resumes"


def counts(bank):
    """return the counts of a bank as one line."""
    bullets = sum(len(e["bullets"]) for e in bank["experience"])
    return (f"{len(bank['header']['lines'])} contact lines, {len(bank['education'])} education, {len(bank['skills'])} skill lines, "
            f"{len(bank['experience'])} entries with {bullets} bullets, {len(bank['projects'])} projects, {len(bank['certifications']['items'])} certifications")


#### commands

def run_extract(args):
    """write the bank for a DOCX, or leave a current bank alone; refuse to replace a stale one without --refresh."""
    docx = pathlib.Path(args.docx) if args.docx else resumes_dir() / "Main Resume.docx"
    out = pathlib.Path(args.out) if args.out else docx.with_suffix(".bank.json")
    bank = extract(docx)
    errors = safety.path_errors(out, REPO, ".json", draft=None, overwrite=True)
    if errors:
        raise Refusal("; ".join(errors))
    if out.is_file():
        old = out.read_bytes()
        try:
            old_sha = json.loads(old).get("sha256")
        except (ValueError, AttributeError, RecursionError):
            old_sha = None
        if old_sha == bank["sha256"]:
            print(f"the bank is current ({bank['sha256'][:12]}); nothing written")
            return 0
        if not args.refresh:
            raise Refusal("the bank on disk is stale (it was read from a different Main Resume.docx); run again with --refresh, the old bank is kept beside it")
        backup = out.with_name(f"{out.stem}.stale-{hashlib.sha256(old).hexdigest()[:8]}.json")
        errors = safety.path_errors(backup, REPO, ".json", draft=None, overwrite=True)
        if errors:
            raise Refusal("; ".join(errors))
        if not backup.exists():
            backup.write_bytes(old)                    # the old bank is kept, never deleted
    out.write_text(json.dumps(bank, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out.name} ({bank['sha256'][:12]}): {counts(bank)}")
    return 0


def run_check(args):
    """refuse a stale bank, then report the forbidden characters in the DOCX by paragraph number."""
    docx = pathlib.Path(args.docx) if args.docx else resumes_dir() / "Main Resume.docx"
    bank = load_bank(args.bank if args.bank else docx.with_suffix(".bank.json"))
    if stale(bank, docx):
        raise Refusal("the bank is stale: Main Resume.docx changed after it was read; run extract --refresh")
    print(f"the bank is current ({bank['sha256'][:12]}): {counts(bank)}")
    found = forbidden(docx)
    for name, indexes in found.items():
        print(f"{name}: {len(indexes)} paragraph(s), numbers {', '.join(map(str, indexes))}")
    if not found:
        print("no forbidden characters in the DOCX")
    return 0


def main(argv=None):
    """run a command and return the exit code: 0 done, 1 refused, 2 unreadable."""
    ap = argparse.ArgumentParser(description="read Main Resume.docx into the bank, or check the bank against it")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("extract", help="write the bank")
    ex.add_argument("--docx", help="the resume DOCX (default: Main Resume.docx in the private folder)")
    ex.add_argument("--out", help="the bank file (default: beside the DOCX)")
    ex.add_argument("--refresh", action="store_true", help="replace a stale bank, keeping the old one")
    ck = sub.add_parser("check", help="refuse a stale bank and report forbidden characters")
    ck.add_argument("--docx")
    ck.add_argument("--bank")
    args = ap.parse_args(argv)
    try:
        return run_extract(args) if args.cmd == "extract" else run_check(args)
    except (Refusal, RecursionError) as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 1
    except (Unreadable, OSError) as e:
        print(f"CANNOT READ: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
