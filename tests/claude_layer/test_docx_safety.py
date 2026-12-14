"""Tests for .claude/skills/generating-resume-docx/scripts/docx_safety.py.
Every value, plan and repo here is synthetic (an invented student, throwaway git repos); no real resume enters this public repo."""
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import unicodedata

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("docx_safety", ROOT / ".claude/skills/generating-resume-docx/scripts/docx_safety.py")
assert spec and spec.loader
safe = importlib.util.module_from_spec(spec)
sys.modules["docx_safety"] = safe
spec.loader.exec_module(safe)

# (function name, arguments, expected message fragment or None for "no error"); each row is one rule
RULES = [
    ("dash_errors", ("x", "word \u2014 word"), "dash"),                 # em dash
    ("dash_errors", ("x", "2024 \u2013 2025"), "dash"),                 # en dash
    ("dash_errors", ("x", "word - word"), "dash"),                      # spaced hyphen
    ("dash_errors", ("x", "-"), "dash"),                                # a lone hyphen
    ("dash_errors", ("x", "- first item"), "dash"),                     # a leading hyphen and space
    ("dash_errors", ("x", "a\uff0db"), "dash"),                         # fullwidth hyphen-minus
    ("dash_errors", ("x", "a\ufe58b"), "dash"),                         # small em dash
    ("dash_errors", ("x", "a\u058ab"), "dash"),                         # Armenian hyphen
    ("dash_errors", ("x", "a \u2192 b"), "arrow"),
    ("dash_errors", ("x", "a \u00b7 b"), "middle dot"),
    ("dash_errors", ("x", "a -- b"), "dash"),                           # a double hyphen outside a URL
    ("dash_errors", ("x", "done.--next"), "dash"),                      # a dot beside a double hyphen is not a URL
    ("dash_errors", ("x", "it.--Done"), "dash"),
    ("dash_errors", ("x", "done--next.Now"), "dash"),                   # only an xn-- label may hold a double hyphen in a host
    ("dash_errors", ("x", "a" + chr(0x2212) + "b"), "dash"),            # the minus sign is not a Pd character
    ("dash_errors", ("x", "a" + chr(0x2796) + "b"), "dash"),            # heavy minus, hyphen bullet, superscript and subscript minus
    ("dash_errors", ("x", "a" + chr(0x2043) + "b"), "dash"),
    ("dash_errors", ("x", "a" + chr(0x207B) + chr(0x208B) + "b"), "dash"),
    ("dash_errors", ("x", "a" + chr(0xFFFE) + "b"), "control"),         # noncharacters and line separators fail in the writer
    ("dash_errors", ("x", "a" + chr(0x2028) + "b"), "control"),
    ("dash_errors", ("x", "a" + chr(0x85) + "b"), "control"),
    ("dash_errors", ("x", "a\x01b"), "control"),                        # a control character or a lone surrogate would crash the writer
    ("dash_errors", ("x", "a\ud800b"), "control"),
    ("dash_errors", ("x", "line one\nline two"), "control"),
    ("dash_errors", ("x", "see xn--bcher-kva.example/a--b and www.example.org/x--y"), None),
    ("dash_errors", ("x", "see https://example.com/a--b and state-of-the-art work"), None),   # -- inside a URL, a joined hyphen
    ("approver_errors", ("Claude", "2026-12-14"), "approved_by"),
    ("approver_errors", ("claude opus 5", "2026-12-14"), "approved_by"),
    ("approver_errors", ("GPT-5", "2026-12-14"), "approved_by"),
    ("approver_errors", ("Codex", "2026-12-14"), "approved_by"),
    ("approver_errors", ("Sonnet 5.5", "2026-12-14"), "approved_by"),
    ("approver_errors", ("Cla" + chr(0x34F) + "ude", "2026-12-14"), "approved_by"),
    ("approver_errors", ("Cl\u200baude", "2026-12-14"), "approved_by"),           # a hidden character splits the name
    ("approver_errors", ("\uff23\uff2c\uff21\uff35\uff24\uff25", "2026-12-14"), "approved_by"),   # fullwidth letters
    ("approver_errors", ("  ", "2026-12-14"), "approved_by"),
    ("approver_errors", (True, "2026-12-14"), "approved_by"),
    ("approver_errors", ("Test Person", "tomorrow"), "approved_on"),
    ("approver_errors", ("Test Person", "2026-13-40"), "approved_on"),
    ("approver_errors", ("Test Person", None), "approved_on"),
    ("approver_errors", ("Test Person", "2026-12-14"), None),
    ("range_errors", ("x", [-1, 5], 400), "range"),
    ("range_errors", ("x", [10, 5], 400), "range"),
    ("range_errors", ("x", [0, 99999], 400), "range"),
    ("range_errors", ("x", "ab", 400), "range"),
    ("range_errors", ("x", [True, 5], 400), "range"),
    ("range_errors", ("x", [1], 400), "range"),
    ("range_errors", ("x", [0, 400], 400), None),
    ("range_errors", ("x", [90, 100], 400), None),
]


@pytest.mark.parametrize("name, args, message", RULES)
def test_each_rule_refuses_its_unsafe_value(name, args, message):
    """a dash form, a model-name approver, a bad date or a bad word range is refused; a clean value passes."""
    errors = getattr(safe, name)(*args)
    if message is None:
        assert errors == []
    else:
        assert any(message in e for e in errors), errors


def test_words_are_counted_without_hidden_characters_and_a_deep_or_odd_plan_is_refused(tmp_path):
    """zero-width characters hide no word, an empty line is refused, and a missing, odd or 5000-deep plan raises Refusal."""
    assert safe.word_count("a\u200bb c") == 2 and safe.word_count("\u200b \u2060\ufeff") == 0
    for hidden in (chr(0x34F), chr(0x17B4), chr(0x17B5), chr(0x180B), chr(0xFE0F)):    # invisible combining marks are not words
        assert safe.word_count(hidden) == 0 and safe.line_errors("x", hidden), hex(ord(hidden))
    assert safe.word_count("e" + chr(0x301)) == 1                                    # an accent still belongs to its letter
    for hidden in "\u200e\u2062\u00ad\u180e\u3164\u2800\u115f":     # format characters and blank fillers are not words
        assert safe.word_count(hidden) == 0 and safe.line_errors("x", hidden), hex(ord(hidden))
    every_dash = [c for c in map(chr, range(0x110000)) if unicodedata.category(c) == "Pd" and c != "-"]
    assert every_dash and all(safe.dash_errors("x", "a" + c + "b") for c in every_dash)    # every Unicode dash punctuation
    assert safe.dash_errors("x", "a\u2212b") and not safe.dash_errors("x", "a-b")
    for url, same in (("ssh://git@ssh.github.com:443/owner/repo.git", "github.com/owner/repo"), ("https://github.com:443/Owner/Repo", "github.com/owner/repo"),
                      ("git@github.com:Owner/Repo.git", "github.com/owner/repo"), ("https://user@github.com/owner/repo/", "github.com/owner/repo"), ("", None)):
        assert safe.normal_url(url) == same, url
    assert safe.line_errors("x", " \u200b ") and not safe.line_errors("x", "a word")
    assert safe.too_deep({"a": [{"b": [1]}]}, 3) and not safe.too_deep({"a": [1]}, 3)
    for text in ("[1, 2]", "{", "[" * 50 + "]" * 50, "[" * 200000 + "]" * 200000):   # odd, broken, too deep, too deep to parse
        plan = tmp_path / "p.json"
        plan.write_text(text, encoding="utf-8")
        with pytest.raises(safe.Refusal):
            safe.load_plan(plan)
    with pytest.raises(safe.Unreadable):                                   # a missing file is exit 2, a bad one is exit 1
        safe.load_plan(tmp_path / "missing.json")
    plan.write_text(json.dumps({"a": 1}), encoding="utf-8")
    assert safe.load_plan(plan) == {"a": 1}


def git(cwd, *args):
    """run git in cwd, fail the test if it fails, and return its output."""
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


def make_repo(path, origin=None, ignore="Altered/*\n"):
    """make a throwaway repo with one commit, an optional origin and an ignore rule, and return it."""
    (path / "Altered").mkdir(parents=True)
    git(path, "init", "-q")
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "Test Person")
    (path / ".gitignore").write_text(ignore, encoding="utf-8")
    git(path, "add", ".gitignore")
    git(path, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "x")
    if origin:
        git(path, "remote", "add", "origin", origin)
    return path


def test_output_path_guard_allows_only_new_ignored_files_outside_this_repo(tmp_path):
    """a directory, an existing file, a wrong suffix or name, a tracked or unignored file, or any path in a worktree or clone of this repo is refused."""
    mine = make_repo(tmp_path / "mine", origin="https://github.com/example/repo.git")
    git(mine, "worktree", "add", "-q", str(tmp_path / "wt"), "-b", "side")
    clone = make_repo(tmp_path / "clone", origin="git@github.com:Example/repo")
    other = make_repo(tmp_path / "other", origin="https://github.com/example/else.git")
    solo = make_repo(tmp_path / "solo")                                    # no origin: only the common git dir can match
    git(solo, "worktree", "add", "-q", str(tmp_path / "solo_wt"), "-b", "side")
    assert any("this repo" in e for e in safe.path_errors(tmp_path / "solo_wt/a.docx", solo, ".docx"))
    loose = tmp_path / "loose"
    loose.mkdir()
    errors = lambda p, **kw: safe.path_errors(p, mine, ".docx", **kw)
    assert errors(loose / "a.docx", draft=False) == [] and errors(other / "Altered/a DRAFT.docx", draft=True) == []
    assert any("directory" in e for e in errors(loose))
    (loose / "a.docx").write_text("x", encoding="utf-8")
    assert any("exists" in e for e in errors(loose / "a.docx"))
    assert errors(loose / "a.docx", overwrite=True) == []
    assert any(".docx" in e for e in errors(loose / "a.txt"))
    assert any("DRAFT" in e for e in errors(loose / "a.docx", draft=True))
    assert any("DRAFT" in e for e in errors(loose / "a DRAFT.docx", draft=False))
    assert any("folder" in e for e in errors(loose / "nope" / "a.docx"))
    for inside in (mine / "Altered/a.docx", tmp_path / "wt/a.docx", clone / "Altered/a.docx", mine / "Altered/../Altered/a.docx"):
        assert any("this repo" in e for e in errors(inside)), inside      # same repo, a worktree of it, a clone with its origin, a .. path
    link = loose / "link.docx"
    os.symlink(mine / "Altered/b.docx", link)                              # a dangling link into this repo
    assert any("this repo" in e for e in errors(link))
    assert any("not git-ignored" in e for e in errors(other / "plain.docx"))
    tracked = other / "Altered/t.docx"
    tracked.write_text("x", encoding="utf-8")
    git(other, "add", "-f", "Altered/t.docx")
    assert any("tracked" in e for e in errors(tracked, overwrite=True))
    assert safe.path_errors(mine / "Altered/p.json", mine, ".json", draft=None)                # the repo itself is refused for a plan too
    assert safe.path_errors(loose / "p.json", mine, ".json", draft=None) == []
