"""
internship-research-loop: PreToolUse hook for the vault write tools (added in C4)
Topic: block a write of an application document into a vault path git does not ignore.

The Jarvis vault is a public git repo. Application documents live in five folders
(GUARDED). A write, append, patch, upload, move or copy that lands in one of them passes
only when `git check-ignore` confirms the target is ignored, so a tracked file or a
folder with no ignore rule blocks. A copy or move out of a guarded folder is held to
the same test at its destination. Program and Contact notes are not guarded: /promote
writes them after Anant's consent. RULES_UNLOCK does not open this guard. Exit 2
blocks; an unreadable payload exits 0 with a warning (hook convention).
A path is folded before the test: symlinks followed, case ignored, `..` folded, and each
part's trailing dots and spaces dropped, because the vault sits on a Windows drive.
"""
import json
import os
import posixpath
import subprocess
import sys

# the Application Documents, Applying and Internship Tracker Standards' folders (read 2026-11-28)
GUARDED = ("20_Progress/Internship/Applying/", "20_Progress/Internship/Cover Letters/Altered/",
           "20_Progress/Internship/Resumes/Altered/", "20_Progress/Internship/Sent/",
           "10_Areas/Career/Internships/Tracker/Each One/")
VAULT_TOOLS = {"mcp__jarvis__vault_write", "mcp__jarvis__vault_append", "mcp__jarvis__vault_patch",
               "mcp__jarvis__vault_move", "mcp__jarvis__vault_copy", "mcp__jarvis__vault_get_upload_url"}
FS_TOOLS = {"mcp__jarvis-fs__write_file", "mcp__jarvis-fs__edit_file", "mcp__jarvis-fs__move_file"}
FILE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
MOVE_TOOLS = {"mcp__jarvis__vault_move", "mcp__jarvis__vault_copy", "mcp__jarvis-fs__move_file"}
# shortcut: the-plan MCP server is a different vault, so JARVIS_DIR's ignore rules cannot judge it; guard it if it ever holds application documents


def clean(text):
    """return a vault-relative path with .. folded and each part's trailing dots and spaces dropped, or None if it escapes."""
    parts = []
    for part in posixpath.normpath(text.lstrip("/")).split("/"):
        if part == "..":
            return None                                # it escapes the vault
        parts.append(part.rstrip(" .") or part)        # Windows drops a trailing dot or space: Sent. is Sent
    return "/".join(parts)


def vault_relative(raw, vault, vault_paths):
    """return raw as a vault-relative path, or None if it lies outside the vault.
    vault_paths is True for the jarvis MCP tools, whose paths are relative to the vault root."""
    text = str(raw).replace("\\", "/")
    if text.startswith("/") and vault is not None:
        full, root = os.path.realpath(text), os.path.realpath(vault)   # follows a symlink into the vault
        if full.lower() == root.lower() or full.lower().startswith(root.lower() + "/"):
            return clean(full[len(root):])             # /mnt/d ignores case, so the prefix test does too
        if not vault_paths:
            return None                                # an absolute path elsewhere on disk
    elif text.startswith("/") and not vault_paths:
        return None
    return clean(text)


def guarded(rel):
    """return True if a vault-relative path is inside an application-document folder."""
    low = rel.lower() + ("/" if not rel.endswith("/") else "")
    return any(low.startswith(g.lower()) for g in GUARDED)


def targets(data, vault):
    """return (sources, destination) vault-relative paths of one tool call; destination None if not a vault write."""
    tool, tool_input = data.get("tool_name"), data.get("tool_input")
    if not isinstance(tool_input, dict):
        return [], None
    if tool in FILE_TOOLS:
        raw = tool_input.get("file_path") or tool_input.get("notebook_path")
        if vault is None or not raw or not str(raw).startswith("/"):
            return [], None                            # a relative Write path is inside the repo, not the vault
        return [], vault_relative(raw, vault, False)
    if tool not in VAULT_TOOLS and tool not in FS_TOOLS:
        return [], None
    vault_paths = tool in VAULT_TOOLS
    if tool in MOVE_TOOLS:
        src = vault_relative(tool_input.get("path") or tool_input.get("source") or "", vault, vault_paths)
        dest = str(tool_input.get("destination") or "")
        if dest.endswith("/") and src:
            dest += posixpath.basename(src)            # a trailing / keeps the source file name
        return [src] if src else [], vault_relative(dest, vault, vault_paths)
    return [], vault_relative(tool_input.get("path") or "", vault, vault_paths)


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
    vault = os.environ.get("JARVIS_DIR") or None
    sources, dest = targets(data, vault)
    if dest is None:
        return None
    if not (guarded(dest) or any(guarded(s) for s in sources)):
        return None
    if vault is None or not os.path.isdir(vault):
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
