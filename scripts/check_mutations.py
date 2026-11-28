"""
internship-research-loop: the "checks can fail" runner (C5)
Topic: apply each listed mutation, expect its named test to fail, restore the file byte for
byte, and expect the test to pass again.

Usage: uv run python scripts/check_mutations.py [--list] [--only ID ...] [--root PATH] [--mutations FILE]
The list is tests/claude_layer/mutations.json, a JSON array of objects with the keys
id, file, old, new and test. `old` must occur exactly once in `file`; `test` is a pytest
node. --list prints the entries and runs nothing.
Exit 0 every mutation turned its test red and every restored test passed; 1 a mutation
survived, an anchor is stale, or a restored test failed; 2 the runner could not run.
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIST = "tests/claude_layer/mutations.json"
KEYS = ("id", "file", "old", "new", "test")


class NotRun(Exception):
    """the runner cannot run on this input."""


def load(path):
    """return the mutation entries from a JSON list, or raise NotRun."""
    try:
        entries = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    # Source: https://docs.python.org/3/library/json.html (JSONDecodeError subclasses ValueError)
    except (OSError, ValueError) as e:
        raise NotRun(f"cannot read {path} ({e})") from e
    if not isinstance(entries, list) or not entries:
        raise NotRun(f"{path} holds no mutation entries")
    for n, entry in enumerate(entries):
        if not isinstance(entry, dict) or any(not isinstance(entry.get(k), str) for k in KEYS):
            raise NotRun(f"{path} entry {n} needs the string keys {', '.join(KEYS)}")
    ids = [entry["id"] for entry in entries]
    if len(set(ids)) != len(ids):
        raise NotRun(f"{path} repeats an id")
    return entries


def pytest(root, node):
    """return the exit code of one pytest node, run with no bytecode so a same-size edit cannot hide."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", node],
                       cwd=root, capture_output=True, text=True, env=env)
    return r.returncode


def run_one(root, entry):
    """apply one mutation and return (outcome, detail); the file is always restored byte for byte."""
    path = root / entry["file"]
    try:
        original = path.read_bytes()
    except OSError as e:
        return "stale", f"cannot read {entry['file']} ({e.strerror})"
    text = original.decode("utf-8")
    count = text.count(entry["old"])
    if count != 1:
        return "stale", f"anchor found {count} times in {entry['file']}, must be exactly once"
    path.write_text(text.replace(entry["old"], entry["new"]), encoding="utf-8")
    try:
        mutated = pytest(root, entry["test"])
    finally:
        path.write_bytes(original)                     # restore before anything else can fail
    if path.read_bytes() != original:
        return "unrestored", f"{entry['file']} differs from its original after restore"
    if mutated == 0:
        return "survived", "the named test still passes with the mutation in place"
    restored = pytest(root, entry["test"])
    if restored != 0:
        return "red-after-restore", f"the named test fails on the restored file (exit {restored})"
    return "caught", f"red (exit {mutated}), then green"


def main(argv=None):
    """run or list the mutations and return the exit code."""
    ap = argparse.ArgumentParser(description="check that every listed mutation turns its named test red")
    ap.add_argument("--root", type=pathlib.Path, default=ROOT)
    ap.add_argument("--mutations", help=f"the list (default <root>/{LIST})")
    ap.add_argument("--only", nargs="+", metavar="ID", help="run only these ids")
    ap.add_argument("--list", action="store_true", help="print the entries and run nothing")
    args = ap.parse_args(argv)
    try:
        entries = load(args.mutations or args.root / LIST)
        if args.only:
            missing = sorted(set(args.only) - {e["id"] for e in entries})
            if missing:
                raise NotRun(f"no entry with id {', '.join(missing)}")
            entries = [e for e in entries if e["id"] in args.only]
    except NotRun as e:
        print(f"VALIDATOR NOT RUN: {e}", file=sys.stderr)
        return 2
    if args.list:
        for e in entries:
            print(f"{e['id']} | {e['file']} | {e['test']}")
        print(f"{len(entries)} mutation(s) listed")
        return 0
    failed = 0
    print("| Id | File | Test | Outcome | Detail |")
    print("|---|---|---|---|---|")
    for e in entries:
        outcome, detail = run_one(args.root, e)
        failed += outcome != "caught"
        print(f"| {e['id']} | `{e['file']}` | `{e['test'].split('::')[-1]}` | {outcome} | {detail} |")
    print(f"{len(entries) - failed} of {len(entries)} caught")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
