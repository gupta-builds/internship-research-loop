"""Tests for .claude/hooks/round_cap.py. HOME is a temp folder, so no real count is read or written."""
import fcntl
import json
import os
import pathlib
import subprocess
import sys

import pytest

HOOK = pathlib.Path(__file__).resolve().parents[2] / ".claude/hooks/round_cap.py"
ACME = "Acme Robotics - Software Intern"               # invented


def run(home, payload, *args):
    """return (exit code, stdout, stderr) of the hook with HOME set to a temp folder."""
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    r = subprocess.run([sys.executable, str(HOOK), *args], input=raw, capture_output=True, text=True,
                       env={**os.environ, "HOME": str(home)})
    return r.returncode, r.stdout, r.stderr


def dispatch(agent, name=ACME, prompt=None):
    """return a PreToolUse payload for one Agent call."""
    text = prompt if prompt is not None else f"APPLICATION: {name}\nDraft it."
    return {"tool_name": "Agent", "tool_input": {"subagent_type": agent, "prompt": text}}


@pytest.mark.parametrize("agent", ["application-drafter", "application-reviewer"])
def test_two_rounds_pass_and_the_third_is_denied(tmp_path, agent):
    for n in (1, 2):
        code, out, err = run(tmp_path, dispatch(agent))
        assert code == 0, err
        assert f"Round {n} of 2" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
    code, _, err = run(tmp_path, dispatch(agent))
    assert code == 2 and "round cap reached" in err and "ask Anant" in err


def test_the_two_roles_and_two_applications_count_separately(tmp_path):
    for _ in range(2):
        assert run(tmp_path, dispatch("application-drafter"))[0] == 0
    assert run(tmp_path, dispatch("application-reviewer"))[0] == 0
    assert run(tmp_path, dispatch("application-drafter", name="Beta Labs - Intern"))[0] == 0


def test_the_file_name_with_and_without_md_is_one_application(tmp_path):
    codes = [run(tmp_path, dispatch("application-reviewer", name=n))[0] for n in (ACME, ACME + ".md", ACME + ".MD ")]
    assert codes == [0, 0, 2]


def test_another_agent_with_the_line_counts_as_a_drafter(tmp_path):
    """a general agent cannot draft around the cap."""
    for _ in range(2):
        assert run(tmp_path, dispatch("general-purpose"))[0] == 0
    assert run(tmp_path, dispatch("application-drafter"))[0] == 2


def test_the_line_counts_wherever_it_sits_in_the_prompt(tmp_path):
    late = dispatch("general-purpose", prompt=f"Here is the brief.\nAPPLICATION: {ACME}\nDraft it.")
    assert [run(tmp_path, late)[0] for _ in range(3)] == [0, 0, 2]


def test_an_agent_without_the_line_is_not_counted(tmp_path):
    for _ in range(3):
        assert run(tmp_path, dispatch("company-researcher", prompt="Research the company.")) == (0, "", "")


@pytest.mark.parametrize("prompt", ["Draft it.", "APPLICATION:   \nDraft it.", "APPLICATION: ../..\nDraft it."])
def test_an_application_agent_must_name_the_application(tmp_path, prompt):
    code, _, err = run(tmp_path, dispatch("application-drafter", prompt=prompt))
    assert code == 2 and "name the application" in err


@pytest.mark.parametrize("payload", [
    '{"tool_input": {"subagent_type": "application-drafter"',            # cut off
    {"tool_input": {"subagent_type": "application-reviewer"}},           # no prompt
    {"tool_input": {"subagent_type": "application-reviewer", "prompt": 3}},
])
def test_an_unreadable_payload_for_an_application_agent_is_denied(tmp_path, payload):
    assert run(tmp_path, payload)[0] == 2


@pytest.mark.parametrize("payload", ["{bad", {"tool_input": {"subagent_type": "Explore"}}])
def test_an_unreadable_payload_for_another_agent_passes(tmp_path, payload):
    assert run(tmp_path, payload)[0] == 0


def test_an_unreadable_count_is_denied(tmp_path):
    rounds = tmp_path / ".local/state/internship-loop/rounds"
    rounds.mkdir(parents=True)
    (rounds / "acme-robotics-software-intern.json").write_text("{half", encoding="utf-8")
    code, _, err = run(tmp_path, dispatch("application-drafter"))
    assert code == 2 and "unreadable" in err


def test_reset_clears_one_application_only(tmp_path):
    for name in (ACME, "Beta Labs - Intern"):
        for _ in range(2):
            run(tmp_path, dispatch("application-drafter", name=name))
    assert run(tmp_path, "", "--reset", ACME)[0] == 0
    assert run(tmp_path, dispatch("application-drafter"))[0] == 0
    assert run(tmp_path, dispatch("application-drafter", name="Beta Labs - Intern"))[0] == 2


def test_a_dispatch_waits_for_the_count_lock(tmp_path):
    """parallel dispatches must not both read the same count."""
    rounds = tmp_path / ".local/state/internship-loop/rounds"
    rounds.mkdir(parents=True)
    payload = tmp_path / "payload.json"
    payload.write_text(json.dumps(dispatch("application-reviewer")), encoding="utf-8")
    env = {**os.environ, "HOME": str(tmp_path)}
    with open(rounds / ".lock", "w") as lock, open(payload) as stdin:
        fcntl.flock(lock, fcntl.LOCK_SH)      # a hook asking for a shared lock would not wait
        proc = subprocess.Popen([sys.executable, str(HOOK)], stdin=stdin, stdout=subprocess.DEVNULL, env=env)
        with pytest.raises(subprocess.TimeoutExpired):
            proc.wait(timeout=1)
        fcntl.flock(lock, fcntl.LOCK_UN)
        assert proc.wait(timeout=10) == 0
