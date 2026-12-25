#!/usr/bin/env python3
"""
internship-research-loop: PreToolUse hook on Agent
Topic: at most two drafter and two reviewer dispatches per application.

A dispatch is counted when the agent is application-drafter or application-reviewer, or
when any agent's prompt has a line `APPLICATION: <name>`, which counts as a drafter round,
so another agent cannot draft around the cap. The count lives outside the repo, and only
Anant clears it, in his own terminal: round_cap.py --reset "<name>".

It counts dispatches, not quality. A message to a running agent is not a dispatch.
Exit 0 allow; 2 deny, with the reason on stderr. An application agent whose payload or
count cannot be read is denied.
"""
import datetime
import fcntl
import json
import pathlib
import re
import sys

CAP = 2
ROLES = {"application-drafter": "drafter", "application-reviewer": "reviewer"}
NAME_LINE = re.compile(r"^APPLICATION:(.*)$", re.MULTILINE)


def state_dir():
    """return the folder that holds one count file per application."""
    return pathlib.Path.home() / ".local/state/internship-loop/rounds"


def slug(name):
    """return the file-safe key for an application name, with or without its .md."""
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower().removesuffix(".md")).strip("-")


def deny(reason):
    """print the reason and return the blocking exit code."""
    print(f"BLOCKED by round_cap: {reason}", file=sys.stderr)
    return 2


def count(key, role):
    """record one dispatch and return its round, or 0 if the cap is already reached."""
    folder = state_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / ".lock", "w") as lock:
        # Source: https://docs.python.org/3/library/fcntl.html#fcntl.flock
        fcntl.flock(lock, fcntl.LOCK_EX)               # parallel dispatches must not read the same count
        path = folder / f"{key}.json"
        state: dict = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"drafter": 0, "reviewer": 0}
        if state[role] >= CAP:
            return 0
        state[role] += 1
        state["date"] = datetime.date.today().isoformat()
        path.write_text(json.dumps(state), encoding="utf-8")
    return state[role]


def reset(name):
    """forget one application's rounds and return the exit code."""
    key = slug(name)
    if not key:
        print('usage: round_cap.py --reset "<application name>"', file=sys.stderr)
        return 2
    (state_dir() / f"{key}.json").unlink(missing_ok=True)
    print(f"reset {key}")
    return 0


def main(argv=None):
    """allow or deny the Agent call on stdin, or reset one application."""
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--reset"]:
        return reset(" ".join(argv[1:]))
    raw = sys.stdin.read()
    try:
        tool = json.loads(raw)["tool_input"]
        kind = str(tool.get("subagent_type") or "")
        names = NAME_LINE.findall(tool["prompt"])
    # Source: https://docs.python.org/3/library/json.html (JSONDecodeError subclasses ValueError)
    except (ValueError, KeyError, TypeError, AttributeError):
        if any(agent in raw for agent in ROLES):
            return deny("unreadable payload for an application agent")
        print("round_cap: unreadable payload, call not counted", file=sys.stderr)
        return 0
    if kind not in ROLES and not names:
        return 0
    key = slug(names[0]) if names else ""
    if not key:
        return deny("name the application: the first line of the prompt is `APPLICATION: <dossier file name>`")
    role = ROLES.get(kind, "drafter")
    try:
        n = count(key, role)
    except (ValueError, KeyError, TypeError):
        return deny(f"the round count for {key} is unreadable; ask Anant to reset it")
    if not n:
        return deny(f"round cap reached for {key}: stop, log `review waiting`, ask Anant")
    note = f"Round {n} of {CAP} for {key} ({role})."
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": note}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
