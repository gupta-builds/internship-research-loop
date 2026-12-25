"""Tests for .claude/hooks/private_path_guard.py.
Every vault here is a synthetic git repo built in tmp_path; no note content is real."""
import json
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HOOK = ROOT / ".claude/hooks/private_path_guard.py"
IGNORE = ("20_Progress/Internship/Applying/*\n20_Progress/Internship/Cover Letters/*\n"
          "20_Progress/Internship/Resumes/\n10_Areas/Career/Internships/Tracker/*\n"
          "10_Areas/Career/Internships/Programs/*\n")   # synthetic, the shape of the vault's rules
TRACKED = "20_Progress/Internship/Applying/Tracked Example.md"
TRACKER = "10_Areas/Career/Internships/Tracker/Each One/Tracked Example.md"


@pytest.fixture
def vault(tmp_path):
    """a synthetic vault repo: the ignore rules, tracked Applying and Tracker notes, a tracked Standard."""
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)
    git("init", "-q")
    (tmp_path / ".gitignore").write_text(IGNORE, encoding="utf-8")
    for rel in (TRACKED, TRACKER, "30_Order/Standards/Example Standard.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("synthetic\n", encoding="utf-8")
    git("add", "-f", ".gitignore", TRACKED, TRACKER, "30_Order/Standards/Example Standard.md")
    return tmp_path


def run(payload, vault=None, unlock=False):
    """return (exit code, stderr) of the hook fed payload."""
    env = {k: v for k, v in os.environ.items() if k not in ("JARVIS_DIR", "RULES_UNLOCK")}
    if vault is not None:
        env["JARVIS_DIR"] = str(vault)
    if unlock:
        env["RULES_UNLOCK"] = "1"
    data = payload if isinstance(payload, str) else json.dumps(payload)
    r = subprocess.run([sys.executable, str(HOOK)], input=data, capture_output=True, text=True, env=env)
    return r.returncode, r.stderr


def call(tool, **tool_input):
    """return a PreToolUse payload for one tool call."""
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input}


#### blocks

@pytest.mark.parametrize("rel", [
    TRACKED,                                                       # ignored folder, but the file is tracked
    "20_Progress/Internship/Sent/Example Role - Example Co/resume.docx",   # Sent/ is not ignored
    TRACKER,
])
def test_write_to_a_public_guarded_path_blocks(vault, rel):
    """write to a public guarded path blocks."""
    code, err = run(call("mcp__jarvis__vault_write", path=rel, content="synthetic"), vault)
    assert code == 2 and "BLOCKED by private_path_guard" in err


@pytest.mark.parametrize("tool", ["mcp__jarvis__vault_append", "mcp__jarvis__vault_patch"])
def test_append_and_patch_are_guarded(vault, tool):
    """append and patch are guarded."""
    assert run(call(tool, path=TRACKED, content="synthetic"), vault)[0] == 2


def test_move_into_a_public_guarded_path_blocks(vault):
    """move into a public guarded path blocks."""
    payload = call("mcp__jarvis__vault_move", path="60_Claude/00_Inbox/x.md",
                   destination="20_Progress/Internship/Sent/Example/")
    assert run(payload, vault)[0] == 2


def test_move_out_of_a_guarded_folder_into_a_tracked_one_blocks(vault):
    """move out of a guarded folder into a tracked one blocks."""
    payload = call("mcp__jarvis__vault_copy", path="20_Progress/Internship/Applying/Private.md",
                   destination="30_Order/Standards/")
    code, err = run(payload, vault)
    assert code == 2 and "30_Order/Standards/Private.md" in err      # a trailing / keeps the file name


def test_filesystem_tool_with_an_absolute_path_blocks(vault):
    """filesystem tool with an absolute path blocks."""
    payload = call("mcp__jarvis-fs__write_file", path=str(vault / TRACKED), content="synthetic")
    assert run(payload, vault)[0] == 2


def test_write_tool_into_the_vault_blocks(vault):
    """write tool into the vault blocks."""
    payload = call("Write", file_path=str(vault / "20_Progress/Internship/Sent/x/posting.md"), content="synthetic")
    assert run(payload, vault)[0] == 2


@pytest.mark.parametrize("rel", [
    "20_progress/internship/sent/x/resume.docx",                   # Windows folders ignore case
    "60_Claude/../20_Progress/Internship/Sent/x/resume.docx",      # .. folded before the prefix test
    "20_Progress\\Internship\\Sent\\x\\resume.docx",               # backslashes
])
def test_spelling_tricks_still_block(vault, rel):
    """spelling tricks still block."""
    assert run(call("mcp__jarvis__vault_write", path=rel, content="synthetic"), vault)[0] == 2


@pytest.mark.parametrize("path", [TRACKED, "/" + TRACKED])      # a vault path may carry a leading slash
def test_unset_vault_root_blocks_a_guarded_path(path):
    """unset vault root blocks a guarded path."""
    code, err = run(call("mcp__jarvis__vault_write", path=path, content="synthetic"))
    assert code == 2 and "JARVIS_DIR" in err


def test_unlock_does_not_open_the_guard(vault):
    """unlock does not open the guard."""
    assert run(call("mcp__jarvis__vault_write", path=TRACKED, content="synthetic"), vault, unlock=True)[0] == 2


#### passes

@pytest.mark.parametrize("rel", [
    "20_Progress/Internship/Applying/New Example.md",               # ignored and untracked
    "20_Progress/Internship/Cover Letters/Altered/Role - Co.docx",
    "20_Progress/Internship/Resumes/Altered/Role - Co.docx",
    "10_Areas/Career/Internships/Tracker/Each One/Current/New Example.md",
])
def test_write_to_an_ignored_guarded_path_passes(vault, rel):
    """write to an ignored guarded path passes."""
    assert run(call("mcp__jarvis__vault_write", path=rel, content="synthetic"), vault) == (0, "")


@pytest.mark.parametrize("rel", [
    "10_Areas/Career/Internships/Programs/Example Program.md",      # /promote writes here after consent
    "10_Areas/Career/Internships/Contacts/Each One/Ongoing/Example.md",
    "30_Order/Standards/Example Standard.md",                      # tracked, but not an application document
])
def test_write_outside_the_guarded_folders_passes(vault, rel):
    """write outside the guarded folders passes."""
    assert run(call("mcp__jarvis__vault_write", path=rel, content="synthetic"), vault)[0] == 0


def test_write_tool_outside_the_vault_passes(vault, tmp_path_factory):
    """write tool outside the vault passes."""
    other = tmp_path_factory.mktemp("repo") / "20_Progress/Internship/Sent/x.md"
    assert run(call("Write", file_path=str(other), content="synthetic"), vault)[0] == 0


def test_other_tools_pass(vault):
    """other tools pass."""
    assert run(call("mcp__jarvis__vault_read", path=TRACKED), vault)[0] == 0


@pytest.mark.parametrize("payload", ["not json", "[1, 2]", json.dumps({"tool_name": "mcp__jarvis__vault_write"})])
def test_unreadable_payload_exits_0(vault, payload):
    """unreadable payload exits 0."""
    assert run(payload, vault)[0] == 0


#### findings from the C4 independent review, kept as tests

def test_upload_url_into_a_public_guarded_path_blocks(vault):
    """upload url into a public guarded path blocks."""
    payload = call("mcp__jarvis__vault_get_upload_url", path="20_Progress/Internship/Sent/x/resume.docx")
    assert run(payload, vault)[0] == 2


def test_vault_prefix_in_another_case_blocks(vault):
    """vault prefix in another case blocks."""
    raw = str(vault).upper() + "/20_Progress/Internship/Sent/x/resume.md"      # /mnt/d ignores case
    assert run(call("Write", file_path=raw, content="synthetic"), vault)[0] == 2


def test_leading_slash_vault_path_blocks(vault):
    """leading slash vault path blocks."""
    payload = call("mcp__jarvis__vault_write", path="/20_Progress/Internship/Sent/x/resume.md", content="synthetic")
    assert run(payload, vault)[0] == 2


def test_symlink_into_a_guarded_folder_blocks(vault, tmp_path_factory):
    """symlink into a guarded folder blocks."""
    (vault / "20_Progress/Internship/Sent").mkdir(parents=True)
    link = tmp_path_factory.mktemp("links") / "sent"
    link.symlink_to(vault / "20_Progress/Internship/Sent")
    assert run(call("Write", file_path=str(link / "new.md"), content="synthetic"), vault)[0] == 2


def test_trailing_dot_folder_blocks(vault):
    """trailing dot folder blocks."""
    payload = call("mcp__jarvis__vault_write", path="20_Progress/Internship/Sent./x.md", content="synthetic")
    assert run(payload, vault)[0] == 2                    # Windows strips the dot, so this is Sent/


def test_heading_move_in_a_patch_is_not_a_file_move(vault):
    """heading move in a patch is not a file move."""
    payload = call("mcp__jarvis__vault_patch", path="20_Progress/Internship/Applying/New Example.md",
                   destination={"parent": None, "place": "first"})
    assert run(payload, vault) == (0, "")


def test_tool_input_that_is_not_an_object_exits_0(vault):
    """tool input that is not an object exits 0."""
    assert run({"tool_name": "Write", "tool_input": "synthetic"}, vault)[0] == 0
