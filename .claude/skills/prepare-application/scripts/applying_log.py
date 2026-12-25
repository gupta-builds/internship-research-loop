"""
internship-research-loop: Applying note Log lines for /prepare-application and /daily-batch
Topic: print one Log line in the Applying Standard's shape, or read a note's Log and say
which step a resumed run starts at.

Usage:
  applying_log.py --format COMMAND STEP STATUS DETAIL [--date YYYY-MM-DD]
  applying_log.py NOTE
The Applying Standard's Log rule: dated entries, one line per event. A step line reads
`- **<date>:** /<command> <step> <done|waiting>: <detail>`. The script reads and prints
only; note-writer appends the line. Exit 0 ok, 1 a malformed Log line, 2 VALIDATOR NOT RUN.
"""
import argparse
import datetime
import pathlib
import re
import sys

COMMANDS = ("prepare-application", "daily-batch")
STEPS = ("gates", "draft", "review", "approval", "documents", "link")     # the two commands' step order
STATUSES = ("done", "waiting")
DATED = re.compile(r"^- \*\*\d{4}-\d{2}-\d{2}:\*\* \S")                   # Applying Standard, Log, Right
STEP_LINE = re.compile(r"^- \*\*\d{4}-\d{2}-\d{2}:\*\* /(?:%s) (%s) (%s): \S.*$"
                       % ("|".join(COMMANDS), "|".join(STEPS), "|".join(STATUSES)))
COMMAND_PREFIX = re.compile(r"^- \*\*\d{4}-\d{2}-\d{2}:\*\* /(?:%s) " % "|".join(COMMANDS))


class NotRun(Exception):
    """the check cannot run on this input."""


class Parser(argparse.ArgumentParser):
    """an argument parser whose usage errors are VALIDATOR NOT RUN."""

    def error(self, message):
        """raise NotRun instead of printing usage and exiting 2."""
        raise NotRun(message)


def format_line(command, step, status, detail, date):
    """return one Log line, or raise NotRun if a part is not allowed."""
    if command not in COMMANDS:
        raise NotRun(f"command must be one of {', '.join(COMMANDS)}")
    if step not in STEPS:
        raise NotRun(f"step must be one of {', '.join(STEPS)}")
    if status not in STATUSES:
        raise NotRun("status must be done or waiting")
    if not detail.strip() or "\n" in detail:
        raise NotRun("detail must be one non-empty line")
    if step == "review" and not re.search(r"\bround [12]\b", detail):
        raise NotRun("a review line names its round: 'round 1' or 'round 2'")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise NotRun("date must be YYYY-MM-DD")      # fromisoformat also takes 20261128 and week dates
    try:
        datetime.date.fromisoformat(date)
    # Source: https://docs.python.org/3/library/datetime.html#datetime.date.fromisoformat (other ISO 8601 forms accepted)
    except ValueError as e:
        raise NotRun(f"date is not a real day ({e})") from e
    return f"- **{date}:** /{command} {step} {status}: {detail.strip()}"


def log_lines(path):
    """return [(line number, text)] for the non-blank lines under '## Log', or raise NotRun."""
    try:
        lines = pathlib.Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as e:
        raise NotRun(f"cannot read {path} ({e})") from e
    out, inside = [], False
    for n, line in enumerate(lines, 1):
        if line.startswith("## "):
            inside = line.strip() == "## Log"          # the next heading ends the section
            continue
        if inside and line.strip():
            out.append((n, line.rstrip()))
    if not any(line.strip() == "## Log" for line in lines):
        raise NotRun(f"{path} has no '## Log' heading")
    return out


def read_log(path):
    """return (findings, next step) for one note's Log."""
    findings, latest = [], {}
    for n, line in log_lines(path):
        if not DATED.match(line):
            findings.append(f"[log] line {n}: not a dated entry | {line}")
            continue
        if COMMAND_PREFIX.match(line):
            m = STEP_LINE.match(line)
            if not m:
                findings.append(f"[log] line {n}: not a step line '/<command> <step> <done|waiting>: <detail>' | {line}")
                continue
            latest[m.group(1)] = m.group(2)            # a later line for a step replaces an earlier one
    for step in STEPS:
        if latest.get(step) != "done":
            return findings, step
    return findings, None


def main(argv=None):
    """print the line or the Log state and return the exit code."""
    ap = Parser(description="format or read Applying note Log lines for the two commands")
    ap.add_argument("note", nargs="?", help="an Applying note to read")
    ap.add_argument("--format", nargs=4, metavar=("COMMAND", "STEP", "STATUS", "DETAIL"))
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    try:
        args = ap.parse_args(argv)
        if args.format:
            command, step, status, detail = args.format
            print(format_line(command, step, status, detail, args.date))
            return 0
        if not args.note:
            raise NotRun("give a NOTE to read or --format")
        findings, step = read_log(args.note)
    except NotRun as e:
        print(f"VALIDATOR NOT RUN: {e}", file=sys.stderr)
        return 2
    for f in findings:
        print(f)
    print(f"{len(findings)} finding(s)")
    print(f"next: {step}" if step else "next: none (every step has a done line)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
