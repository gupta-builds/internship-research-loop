"""
internship-research-loop: generating-resume-docx skill
Topic: the safety rules every private application file must pass before it is written: dashes and
symbols, the approver, word ranges, a hostile plan, and the output path. No model call.
Duplicate work: the letter generator holds weaker copies of these rules. A later change points
that generator at this module and deletes its copies.
"""
import datetime
import json
import os
import pathlib
import re
import subprocess
import unicodedata
import urllib.parse

FILLERS = "\u115f\u1160\u3164\uffa0\u2800"           # blank characters that are letters or symbols, not format characters
CONTROL = re.compile("[\x00-\x08\x0a-\x1f\x7f-\x9f\u2028\u2029\ufffe\uffff\ud800-\udfff]")   # a tab is allowed; the rest would crash the writer or break a line
ARROWS = re.compile("[\u2190-\u21ff\u27f5-\u27ff]")
MIDDLE_DOTS = re.compile("[\u00b7\u2219\u22c5]")
LABEL = r"(?:xn--[a-z0-9-]+|[a-z0-9]+(?:-[a-z0-9]+)*)"      # a host label; a double hyphen is allowed only after xn
URL_TOKEN = re.compile(r"(?:https?://|www\.)\S+|(?:" + LABEL + r"\.)+[a-z]{2,}(?:/\S*)?", re.IGNORECASE)
BANNED_NAMES = ("claude", "sonnet", "opus", "haiku", "gpt", "codex")   # a model is never the approver
MAX_DEPTH = 12                                          # a real plan nests to about 5


class Refusal(ValueError):
    """a rule is broken; the message says which."""


class Unreadable(Exception):
    """a file is missing or cannot be opened; a command exits 2 for it."""


#### text rules

def visible(text):
    """return text without format characters (zero-width, bidi marks, soft hyphen), invisible combining marks and blank fillers."""
    return "".join(c for c in str(text or "") if unicodedata.category(c) not in ("Cf", "Mn") and c not in FILLERS)


def is_dash(c):
    """return True for any Unicode dash punctuation or a minus-like sign, but not the plain hyphen."""
    return c != "-" and (unicodedata.category(c) == "Pd" or c in "\u2212\u2796\u2043\u207b\u208b")


def word_count(text):
    """return the words in a text, ignoring characters that show nothing."""
    return len(visible(text).split())


def line_errors(label, text):
    """return an error for a line with no visible word."""
    return [] if word_count(text) else [f"{label} has no visible words"]


def dash_errors(label, text):
    """return the dash, arrow and middle-dot breaks in a text, one message each."""
    text = str(text or "")
    out = []
    bad_dash = any(is_dash(c) for c in text)
    for token in text.split():
        if re.fullmatch("-+", token) or ("--" in token and not URL_TOKEN.fullmatch(token.strip("()[],.;:"))):
            bad_dash = True                             # a lone or leading hyphen, or a double hyphen outside a URL
    if bad_dash:
        out.append(f"{label} holds a dash or a lone hyphen; use a comma, a colon or 'to'")
    if CONTROL.search(text):
        out.append(f"{label} holds a control character, a line break or a lone surrogate")
    if ARROWS.search(text):
        out.append(f"{label} holds an arrow; use 'to' or a comma")
    if MIDDLE_DOTS.search(text):
        out.append(f"{label} holds a middle dot; use a comma or a pipe")
    return out


def range_errors(label, words, ceiling):
    """return an error unless words is two whole numbers with 0 <= low <= high <= ceiling."""
    ok = (isinstance(words, (list, tuple)) and len(words) == 2 and all(type(n) is int for n in words)
          and 0 <= words[0] <= words[1] <= ceiling)
    return [] if ok else [f"{label} has a word range {words!r} that is not 0 <= low <= high <= {ceiling}"]


#### the approver

def approver_errors(approved_by, approved_on):
    """return errors unless approved_by names a person and approved_on is an ISO date."""
    out = []
    name = approved_by if isinstance(approved_by, str) else ""
    folded = unicodedata.normalize("NFKC", visible(name)).casefold()     # fullwidth letters and hidden characters do not hide a model
    if not re.search(r"[^\W\d_]", name) or len(name) > 80 or any(n in folded for n in BANNED_NAMES):
        out.append("approved_by must be the name of the person who approved, never a model")
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(approved_on)):
            raise ValueError(approved_on)
        datetime.date.fromisoformat(approved_on)
    except (TypeError, ValueError):
        out.append("approved_on must be a date such as 2026-12-14")
    return out


#### the plan file

def too_deep(node, limit=MAX_DEPTH):
    """return True if a parsed JSON value nests deeper than limit, without recursing."""
    stack = [(node, 1)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, (dict, list)):
            if depth > limit:
                return True
            children = item.values() if isinstance(item, dict) else item
            stack.extend((child, depth + 1) for child in children)
    return False


def load_plan(path):
    """return a plan file as a dict; raise Unreadable for a missing file and Refusal for a bad, odd or deeply nested one."""
    try:
        plan = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise Unreadable(f"cannot read the plan {pathlib.Path(path).name}: {e.strerror}") from e
    except (ValueError, RecursionError) as e:                # bad UTF-8, bad JSON, or a list too deep to parse
        raise Refusal(f"cannot read the plan {pathlib.Path(path).name}: {type(e).__name__}") from e
    if not isinstance(plan, dict) or too_deep(plan):
        raise Refusal(f"the plan must be a JSON object nested at most {MAX_DEPTH} deep")
    return plan


#### the output path

def git(folder, *args):
    """run git in a folder and return the finished process."""
    try:
        return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True,
                              env={**os.environ, "LC_ALL": "C"})      # the not-a-repository test reads English
    except OSError as e:
        raise Refusal(f"git could not run, so the path cannot be judged: {e}") from e


def normal_url(url):
    """return host/owner/repo of a git remote url, lowercase, or None; a port, a user and .git are dropped."""
    try:
        if "://" in url:
            parts = urllib.parse.urlsplit(url)
            host, path = parts.hostname or "", parts.path
        else:
            m = re.match(r"^(?:[^@/]+@)?([^:/]+):(.+)$", url)         # git@host:owner/repo
            host, path = (m.group(1), m.group(2)) if m else ("", "")
    except ValueError:
        return None
    host = "github.com" if host.lower() == "ssh.github.com" else host.lower()    # GitHub's ssh over port 443
    path = re.sub(r"(?:\.git)?/*$", "", path.strip("/")).lower()
    return f"{host}/{path}" if host and path else None


def identity(folder):
    """return (git common dir, origin) of the work tree that holds folder, or None outside any work tree."""
    top = git(folder, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        if "not a git repository" in top.stderr:
            return None
        raise Refusal(f"git could not judge {folder}: {top.stderr.strip()}")
    common = git(folder, "rev-parse", "--git-common-dir").stdout.strip()
    return pathlib.Path(folder, common).resolve(), normal_url(git(folder, "remote", "get-url", "origin").stdout.strip())


def path_errors(path, repo, suffix, draft=None, overwrite=False):
    """return every break in an output path; draft is None for a file that needs no DRAFT rule."""
    path = pathlib.Path(path).resolve()                  # follows symlinks and ..
    if path.is_dir():
        return [f"{path.name} is a directory; the output must name a file"]
    errors = []
    if path.suffix != suffix:
        errors.append(f"the output must be a {suffix} file")
    if draft is not None and draft != ("DRAFT" in path.name):
        errors.append("a draft preview needs DRAFT in its file name, and a final file must not have it")
    if path.exists() and not overwrite:
        errors.append(f"{path.name} already exists; pass --overwrite to replace it")
    if not path.parent.is_dir():
        return errors + [f"the folder {path.parent} does not exist"]
    try:
        here, mine = identity(path.parent), identity(repo)
        if here is None:
            return errors                                # outside any work tree: nothing to publish
        if mine and (here[0] == mine[0] or (here[1] and here[1] == mine[1])):
            errors.append(f"{path.name} is inside this repo (a worktree or clone of it); applications are private and the repo is public")
        elif git(path.parent, "ls-files", "--error-unmatch", "--", path.name).returncode == 0:
            errors.append(f"{path.name} is tracked by git; a public repo could publish it")
        elif git(path.parent, "check-ignore", "-q", "--", path.name).returncode != 0:
            errors.append(f"{path.name} is not git-ignored (or git could not judge it); a public repo could publish it")
    except Refusal as e:
        errors.append(str(e))
    return errors
