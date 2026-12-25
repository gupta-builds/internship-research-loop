#!/usr/bin/env python3
"""
internship-research-loop: seeded mutation sampler, report only
Topic: flip a few operators in the Claude-layer and CI scripts a branch changed, run the
tests that name each script, and print the flips that no test noticed.

The mutation list in tests/claude_layer/mutations.json holds rows its author chose; this
draws rows nobody chose. Comments and strings are never mutated. A survivor is something to
read, not a failure: some flips change nothing a user can see.

Usage: sample_mutations.py [--base origin/master] [--per-file 5] [--seed 7] [file ...]
Exit 0 report printed (with or without survivors); 2 could not run.
"""
import argparse
import io
import os
import pathlib
import random
import re
import subprocess
import sys
import tokenize

SCRIPT_RE = re.compile(r"^(\.claude/hooks/|\.claude/skills/[^/]+/scripts/|scripts/).+\.(py|sh)$")
FLIPS = {"==": "!=", "!=": "==", "<": "<=", "<=": "<", ">": ">=", ">=": ">",
         "and": "or", "or": "and", "True": "False", "False": "True"}
SHELL_FLIPS = {"&&": "||", "||": "&&", "-eq": "-ne", "-ne": "-eq"}
TIMEOUT = 300                                          # a flip that hangs a test counts as noticed


def candidates(path, text):
    """return (line, start column, old, new) for every flip the file allows."""
    found = []
    if path.suffix == ".sh":
        for row, line in enumerate(text.splitlines(), 1):
            if not line.lstrip().startswith("#"):
                found += [(row, m.start(), m.group(), SHELL_FLIPS[m.group()])
                          for m in re.finditer(r"&&|\|\||-eq\b|-ne\b", line)]
        return found
    previous = ""
    # Source: https://docs.python.org/3/library/tokenize.html (strings and comments are their own tokens)
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        row, col = tok.start
        if tok.type in (tokenize.OP, tokenize.NAME) and tok.string in FLIPS:
            found.append((row, col, tok.string, FLIPS[tok.string]))
        elif tok.type == tokenize.NUMBER and previous == "return" and tok.string in ("0", "2"):
            found.append((row, col, tok.string, "2" if tok.string == "0" else "0"))
        previous = tok.string
    return found


def mutate(text, row, col, old, new):
    """return text with the one token at (row, col) replaced."""
    lines = text.splitlines(keepends=True)
    lines[row - 1] = lines[row - 1][:col] + new + lines[row - 1][col + len(old):]
    return "".join(lines)


def tests_for(root, name):
    """return the test files that name the script."""
    return [str(p) for p in sorted((root / "tests").rglob("test_*.py")) if name in p.read_text(encoding="utf-8")]


def passes(root, tests):
    """return True if the named test files pass."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests],
                           cwd=root, capture_output=True, env=env, timeout=TIMEOUT)
    # Source: https://docs.python.org/3/library/subprocess.html (run raises TimeoutExpired)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0


def sample(root, rel, per_file, seed):
    """return (number of flips run, survivor lines, note) for one script; the file is always restored."""
    path = root / rel
    tests = tests_for(root, path.name)
    if not tests:
        return 0, [], "no test file names it"
    original = path.read_bytes()
    text = original.decode("utf-8")
    pool = candidates(path, text)
    chosen = sorted(random.Random(seed).sample(pool, min(per_file, len(pool))))
    if not passes(root, tests):
        return 0, [], "its tests fail before any change"
    survivors = []
    try:
        for row, col, old, new in chosen:
            path.write_text(mutate(text, row, col, old, new), encoding="utf-8")
            if passes(root, tests):
                survivors.append(f"{rel}:{row} `{old}` to `{new}`")
    finally:
        path.write_bytes(original)
    return len(chosen), survivors, ""


def changed_scripts(root, base):
    """return the scripts that differ between base and HEAD, or raise CalledProcessError."""
    out = subprocess.run(["git", "diff", "--name-only", "--diff-filter=d", f"{base}...HEAD"],
                         cwd=root, capture_output=True, text=True, check=True).stdout
    return [p for p in out.splitlines() if SCRIPT_RE.match(p)]


def main(argv=None):
    """print the report and return the exit code."""
    ap = argparse.ArgumentParser(description="report mutations of changed scripts that no test notices")
    ap.add_argument("files", nargs="*", help="scripts to sample (default: those changed since --base)")
    ap.add_argument("--root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1])
    ap.add_argument("--base", default="origin/master")
    ap.add_argument("--per-file", type=int, default=5)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args(argv)
    try:
        files = args.files or changed_scripts(args.root, args.base)
        total, survivors = 0, []
        for rel in files:
            ran, found, note = sample(args.root, rel, args.per_file, args.seed)
            total += ran
            survivors += found
            print(f"{rel}: {ran} flip(s), {len(found)} survived{'; ' + note if note else ''}")
    except (subprocess.CalledProcessError, OSError, tokenize.TokenError, SyntaxError) as e:
        print(f"VALIDATOR NOT RUN: {e}", file=sys.stderr)
        return 2
    for line in survivors:
        print(f"survivor: {line}")
    print(f"{len(survivors)} of {total} sampled mutation(s) survived in {len(files)} changed script(s); report only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
