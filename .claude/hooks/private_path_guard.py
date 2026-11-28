"""
internship-research-loop: PreToolUse hook for the vault write tools (added in C4)
Topic: block a write of an application document into a vault path git does not ignore.

The Jarvis vault is a public git repo. Application documents live in five folders
(GUARDED). A write, append, patch, move or copy that lands in one of them passes
only when `git check-ignore` confirms the target is ignored, so a tracked file or a
folder with no ignore rule blocks. A copy or move out of a guarded folder is held to
the same test at its destination. Program and Contact notes are not guarded: /promote
writes them after Anant's consent. RULES_UNLOCK does not open this guard. Exit 2
blocks; an unreadable payload exits 0 with a warning (hook convention).
"""
import json
import os
import pathlib
import posixpath
import subprocess
import sys

# the Application Documents, Applying and Internship Tracker Standards' folders (read 2026-11-28)
GUARDED = ("20_Progress/Internship/Applying/", "20_Progress/Internship/Cover Letters/Altered/",
           "20_Progress/Internship/Resumes/Altered/", "20_Progress/Internship/Sent/",
           "10_Areas/Career/Internships/Tracker/Each One/")
VAULT_TOOLS = {"mcp__jarvis__vault_write", "mcp__jarvis__vault_append", "mcp__jarvis__vault_patch",
               "mcp__jarvis__vault_move", "mcp__jarvis__vault_copy",
               "mcp__jarvis-fs__write_file", "mcp__jarvis-fs__edit_file", "mcp__jarvis-fs__move_file"}
FILE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}


def vault_relative(raw, vault):
    """return raw as a normalized vault-relative posix path, or None if it lies outside the vault."""
    text = str(raw).replace("\\", "/")
    if text.startswith("/"):
        if vault is None:
            return None
        try:
            text = pathlib.PurePosixPath(posixpath.normpath(text)).relative_to(vault).as_posix()
        except ValueError:
            return None                                # an absolute path elsewhere on disk
    text = posixpath.normpath(text.lstrip("/"))
    return None if text.startswith("..") else text


def guarded(rel):
    """return True if a vault-relative path is inside an application-document folder."""
    low = rel.lower() + ("/" if not rel.endswith("/") else "")
    return any(low.startswith(g.lower()) for g in GUARDED)


def targets(data, vault):
    """return (sources, destination) vault-relative paths of one tool call; destination None if not a vault write."""
    tool, tool_input = data.get("tool_name"), data.get("tool_input") or {}
    if tool in FILE_TOOLS:
        raw = tool_input.get("file_path") or tool_input.get("notebook_path")
        if vault is None or not raw or not str(raw).startswith("/"):
            return [], None                            # a relative Write path is inside the repo, not the vault
        rel = vault_relative(raw, vault)
        return [], rel
    if tool not in VAULT_TOOLS:
        return [], None
    if "destination" in tool_input:                    # move or copy
        src = vault_relative(tool_input.get("path") or tool_input.get("source") or "", vault)
        dest = str(tool_input.get("destination") or "")
        if dest.endswith("/") and src:
            dest += posixpath.basename(src)            # a trailing / keeps the source file name
        return [src] if src else [], vault_relative(dest, vault)
    return [], vault_relative(tool_input.get("path") or "", vault)


def ignored(vault, rel):
    """return (True, None) if git ignores rel in the vault, else (False, the reason)."""
    try:
        r = subprocess.run(["git", "-C", str(vault), "check-ignore", "-q", "--", rel],
                           capture_output=True, text=True, timeout=10)
    # Source: https://docs.python.org/3/library/subprocess.html (run raises TimeoutExpired)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"git check-ignore could not run ({e})"
    if r.returncode == 0:
        return True, None
    if r.returncode == 1:
        return False, "the public vault repo tracks it or has no ignore rule for it"
    return False, f"git check-ignore exited {r.returncode}"


def check(data):
    """return a block message for this tool call, or None if it may run."""
    root = os.environ.get("JARVIS_DIR")
    vault = pathlib.PurePosixPath(posixpath.normpath(root)) if root else None
    sources, dest = targets(data, vault)
    if dest is None:
        return None
    if not (guarded(dest) or any(guarded(s) for s in sources)):
        return None
    if vault is None or not pathlib.Path(str(vault)).is_dir():
        return f"{dest}: JARVIS_DIR is not set to the vault, so the ignore rules cannot be checked"
    ok, reason = ignored(vault, dest)
    return None if ok else f"{dest}: {reason}"


def main():
    """read the payload, print the block to stderr and return the exit code."""
    try:
        data = json.load(sys.stdin)
    # Source: https://docs.python.org/3/library/json.html (JSONDecodeError subclasses ValueError)
    except ValueError:
        print("private_path_guard: unreadable payload, not checked", file=sys.stderr)
        return 0
    if not isinstance(data, dict):
        print("private_path_guard: payload is not an object, not checked", file=sys.stderr)
        return 0
    msg = check(data)
    if msg:
        print(f"BLOCKED by private_path_guard: {msg}. Application documents may only be written where "
              "git ignores them, because the vault repo is public. Instead: stop and tell Anant which "
              "path needs an ignore rule or a `git rm --cached`; do not write the content elsewhere.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
