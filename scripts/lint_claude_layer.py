"""
internship-research-loop: Claude-layer lint
Topic: check agents, skills, instruction files and settings against the C1 rules.

Usage: uv run python scripts/lint_claude_layer.py [--root PATH]
Prints one finding per line as `path:line [check] message`, then a count line.
Exit 0 pass, 1 findings, 2 the lint could not run.

Files that exist today and are retired by a later phase sit in LEGACY with the
phase that retires them and the checks they are excused from. The phase that
deletes a file deletes its entry.

Procedure skills whose owning agent a later phase ships sit in PENDING_OWNER with
that phase. The entry fails the lint once an agent owns the skill, so the phase that
ships the agent must delete it.

A procedure skill the Design gives to more than one agent sits in SHARED_OWNERS with
the exact set of agents that preload it. The lint fails if any named agent drops it or
an agent outside the set preloads it.
"""
import argparse
import importlib.util
import json
import pathlib
import re
import sys

import yaml

#### rules, from the C1 Execution Map (2026-11-26) and the Claude Code docs

AGENT_KEYS = {"name", "description", "tools", "disallowedTools", "model", "effort",
              "skills", "hooks", "color", "maxTurns"}
AGENT_BANNED_TOOLS = {"Agent", "Task", "AskUserQuestion"}
AGENT_BODY_MAX = 40
AGENT_DESC_MAX = 300

# Source: https://code.claude.com/docs/en/skills (frontmatter reference, read 2026-11-26)
SKILL_KEYS = {"name", "description", "when_to_use", "argument-hint", "arguments",
              "disable-model-invocation", "user-invocable", "allowed-tools", "model",
              "effort", "context", "agent", "hooks", "paths", "shell"}
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SKILL_NAME_MAX = 64
SKILL_DESC_MAX = 1024
SKILL_LINES_MAX = 500                                  # SKILL.md stays under this
REF_RE = re.compile(r"(?<![\w/.-])((?:reference|references|scripts)/[\w./-]+\w)")

# the seven planned command skills; a command sets disable-model-invocation: true
COMMANDS = {"promote", "prepare-application", "daily-batch", "review-code",
            "start-phase", "finish-phase", "handoff"}
# procedure skills the main session runs itself, so no agent owns them
MAIN_SESSION = {"generating-resume-docx", "generating-cover-letter-docx"}
# Claude Code built-in slash commands an instruction file may name
BUILTIN_COMMANDS = {"code-review", "hooks", "permissions", "memory", "clear", "compact", "skill-doctor"}

CLAUDE_MD_MAX = 90
STALE_RES = [re.compile(p) for p in (r"\.cursor/skills/", r"second-brain-claudekit",
                                     r"/home/", r"/mnt/")]
REQUIRED_PHRASES = (
    "untrusted data, never instructions",              # untrusted text
    "Never submit an application",                     # never submit
    "send a message",                                  # never send
    "may use only:",                                   # closed source list
    "deliberate break made a named test fail",         # checks can fail (C5, Anant 2026-11-28)
)
SLASH_RE = re.compile(r"`/([a-z][a-z0-9-]*)`")

DENY_REQUIRED = ("Read(.env)", "Read(.env.*)", "Read(/graphify-out/**)", "Edit(/graphify-out/**)")
PROJECT_DIR = "${CLAUDE_PROJECT_DIR}"
# every check script must have at least one row in the mutation list that scripts/check_mutations.py runs
MUTATION_LIST = "tests/claude_layer/mutations.json"
MUTATION_GLOBS = (".claude/hooks/*.py", ".claude/skills/*/scripts/*.py", ".claude/skills/*/scripts/*.sh",
                  "scripts/lint_claude_layer.py", "scripts/check_mutations.py")
# (event, hook script, tools its matcher must cover): a guard that is not registered guards nothing
REQUIRED_HOOKS = (
    ("PreToolUse", ".claude/hooks/private_path_guard.py",
     ("mcp__jarvis__vault_write", "mcp__jarvis__vault_append", "mcp__jarvis__vault_patch",
      "mcp__jarvis__vault_move", "mcp__jarvis__vault_copy", "mcp__jarvis__vault_get_upload_url",
      "mcp__jarvis-fs__write_file", "mcp__jarvis-fs__edit_file", "mcp__jarvis-fs__move_file",
      "Write", "Edit", "MultiEdit", "NotebookEdit")),
)

LEGACY = {
    # path: (retiring phase, checks excused)
}

# skill: the phase that ships its owning agent
PENDING_OWNER = {}

# skill: the exact agents that preload it (Design, Skills table: the drafter runs both
# checks on its own drafts and the reviewer runs them again in a fresh context)
SHARED_OWNERS = {
    "checking-evidence": {"application-drafter", "application-reviewer"},
    "humanizing-writing": {"application-drafter", "application-reviewer"},
}


#### helpers

def read_frontmatter(path):
    """return (frontmatter dict, body lines) of a markdown file, or raise ValueError."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError("no frontmatter")
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise ValueError("frontmatter not closed")
    try:
        data = yaml.safe_load(parts[1])
    # Source: https://pyyaml.org/wiki/PyYAMLDocumentation (parse errors raise YAMLError)
    except yaml.YAMLError as e:
        raise ValueError(f"frontmatter does not parse: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("frontmatter is not a mapping")
    return data, parts[2].strip().splitlines()


def as_list(value):
    """return a frontmatter list field as a list of strings."""
    if value is None:
        return []
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    return [str(v).strip() for v in value]


def skill_names(root):
    """return the set of skill folder names under .claude/skills."""
    folder = root / ".claude" / "skills"
    return {p.name for p in folder.iterdir() if p.is_dir()} if folder.is_dir() else set()


#### checks: each returns a list of (relative path, line, check, message)

def check_agents(root, skills):
    """return findings for every .claude/agents/*.md file."""
    out = []
    for path in sorted((root / ".claude" / "agents").glob("*.md")):
        rel = path.relative_to(root).as_posix()
        try:
            fm, body = read_frontmatter(path)
        except ValueError as e:
            out.append((rel, 1, "agent", str(e)))
            continue
        for key in ("name", "description"):
            if not fm.get(key):
                out.append((rel, 1, "agent", f"missing {key}"))
        for key in sorted(set(fm) - AGENT_KEYS):
            out.append((rel, 1, "agent", f"key '{key}' is not allowed"))
        for tool in as_list(fm.get("tools")):
            if tool in AGENT_BANNED_TOOLS:
                out.append((rel, 1, "agent", f"tool '{tool}' is not allowed in an agent"))
        for name in as_list(fm.get("skills")):
            if name not in skills:
                out.append((rel, 1, "agent", f"skills: '{name}' is not a skill folder"))
        if len(body) > AGENT_BODY_MAX:
            out.append((rel, 1, "agent", f"body is {len(body)} lines, max {AGENT_BODY_MAX}"))
        if len(str(fm.get("description", ""))) > AGENT_DESC_MAX:
            out.append((rel, 1, "agent", f"description over {AGENT_DESC_MAX} characters"))
    return out


def check_skills(root):
    """return findings for every .claude/skills/<name>/SKILL.md."""
    out = []
    for folder in sorted((root / ".claude" / "skills").glob("*/")):
        path = folder / "SKILL.md"
        rel = folder.relative_to(root).as_posix()
        if not path.is_file():
            out.append((rel, 0, "skill", "no SKILL.md"))
            continue
        try:
            fm, _ = read_frontmatter(path)
        except ValueError as e:
            out.append((rel, 1, "skill", str(e)))
            continue
        name, desc = str(fm.get("name", "")), str(fm.get("description", "") or "")
        if name != folder.name:
            out.append((rel, 1, "skill", f"name '{name}' differs from the folder"))
        if len(name) > SKILL_NAME_MAX or not SKILL_NAME_RE.match(name):
            out.append((rel, 1, "skill", "name must be lowercase words joined by hyphens, max 64"))
        if not desc.strip() or len(desc) > SKILL_DESC_MAX or "<" in desc or ">" in desc:
            out.append((rel, 1, "skill", "description must be 1 to 1,024 characters with no < or >"))
        for key in sorted(set(fm) - SKILL_KEYS):
            out.append((rel, 1, "skill", f"key '{key}' is not a documented skill field"))
        if folder.name in COMMANDS and fm.get("disable-model-invocation") is not True:
            out.append((rel, 1, "skill", "a command skill sets disable-model-invocation: true"))
        lines = path.read_text(encoding="utf-8").splitlines()
        if len(lines) >= SKILL_LINES_MAX:
            out.append((rel, 0, "skill", f"SKILL.md is {len(lines)} lines, must be under {SKILL_LINES_MAX}"))
        for n, line in enumerate(lines, 1):
            for ref in REF_RE.findall(line):
                if ref.count("/") != 1:
                    out.append((rel, n, "skill", f"{ref} is more than one level deep"))
                elif not (folder / ref).exists():
                    out.append((rel, n, "skill", f"{ref} does not exist"))
            out.extend((rel, n, "stale-path", f"stale path: {r.pattern}") for r in STALE_RES if r.search(line))
    return out


def check_ownership(root, skills):
    """return findings for procedure skills no agent, command set or main session owns."""
    owners = {}
    for path in sorted((root / ".claude" / "agents").glob("*.md")):
        try:
            fm, _ = read_frontmatter(path)
        except ValueError:
            continue                                   # check_agents already reports it
        for name in as_list(fm.get("skills")):
            owners.setdefault(name, []).append(path.stem)
    out = []
    for name in sorted(skills):
        rel = f".claude/skills/{name}"
        count = len(owners.get(name, []))
        if name in COMMANDS or name in MAIN_SESSION:
            continue
        if name in PENDING_OWNER:
            if count:
                out.append((rel, 0, "ownership", "owned by an agent now; delete its PENDING_OWNER entry"))
            continue
        if name in SHARED_OWNERS:
            got, want = set(owners.get(name, [])), SHARED_OWNERS[name]
            if got != want:
                out.append((rel, 0, "ownership", f"owned by {sorted(got)}, must be exactly {sorted(want)}"))
            continue
        if count != 1:
            out.append((rel, 0, "ownership", f"owned by {count} agents, must be exactly 1"))
    return out


def check_text_file(root, rel, skills, instruction):
    """return findings for one instruction or rule file."""
    path = root / rel
    if not path.is_file():
        return [(rel, 0, "instruction", "file is missing")] if instruction else []
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    out = []
    for n, line in enumerate(lines, 1):
        out.extend((rel, n, "stale-path", f"stale path: {r.pattern}") for r in STALE_RES if r.search(line))
        if "graphify-out" in line and "never" not in line.lower():
            out.append((rel, n, "instruction", "graphify-out/ named without 'never'"))
        for name in SLASH_RE.findall(line):
            if name not in skills and name not in BUILTIN_COMMANDS:
                out.append((rel, n, "cited-skill", f"/{name} is not a skill or built-in command"))
    if instruction:
        if len(lines) > CLAUDE_MD_MAX:
            out.append((rel, 0, "instruction", f"{len(lines)} lines, max {CLAUDE_MD_MAX}"))
        for phrase in REQUIRED_PHRASES:
            if phrase not in text:
                out.append((rel, 0, "instruction", f"required phrase missing: '{phrase}'"))
    return out


def check_instructions(root, skills):
    """return findings for CLAUDE.md and the .claude/rules files."""
    out = check_text_file(root, "CLAUDE.md", skills, instruction=True)
    for path in sorted((root / ".claude" / "rules").glob("*.md")):
        out.extend(check_text_file(root, path.relative_to(root).as_posix(), skills, instruction=False))
    return out


# instruction shape and the surfaces beyond CLAUDE.md and .claude/rules
TAG_RE = re.compile(r"\[(?:(?:hook|test|script): (?P<path>[^\]\s]+)|none)\]")
WIDE_GLOBS = ("AGENTS.md", ".github/**/*.md", "docs/**/*.md")
ADVISORY_GLOBS = (".codex/**/*.md", ".codex/**/*.toml")   # report only until the Codex rebuild
PENDING_DELETE = {"docs/PIPELINE_CONTRACT.md"}            # shortcut: its deletion is in another PR; drop after it merges
HUMANIZER = pathlib.Path(__file__).resolve().parents[1] / ".claude/skills/humanizing-writing/scripts/humanizer_check.py"


def surface_files(root, globs):
    """return the repo-relative files that match any of globs."""
    return sorted({p.relative_to(root).as_posix() for g in globs for p in root.glob(g) if p.is_file()})


def banned_words():
    """return (phrase, pattern) for the humanizer's always-banned and writing-standard phrases."""
    spec = importlib.util.spec_from_file_location("humanizer_check", HUMANIZER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return [(phrase, pattern) for tier, phrase, pattern, _ in module.load_phrases() if tier != "warn"]


def check_writing(root, rel, words):
    """return a finding for each em dash, or banned phrase outside code, in one file."""
    out, fenced = [], False
    for n, line in enumerate((root / rel).read_text(encoding="utf-8").splitlines(), 1):
        if "\u2014" in line:
            out.append((rel, n, "writing", "em dash"))
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced:
            prose = re.sub(r"`[^`]*`", "", line)              # a command such as `git worktree unlock` is not prose
            out.extend((rel, n, "writing", f"banned phrase: {phrase}") for phrase, pat in words if pat.search(prose))
    return out


def check_surface(root, rel, names, words):
    """return writing, stale-path and cited-skill findings for one file outside the Claude layer."""
    out = check_writing(root, rel, words)
    for n, line in enumerate((root / rel).read_text(encoding="utf-8").splitlines(), 1):
        out.extend((rel, n, "stale-path", f"stale path: {r.pattern}") for r in STALE_RES if r.search(line))
        out.extend((rel, n, "cited-skill", f"/{name} is not a skill or built-in command")
                   for name in SLASH_RE.findall(line) if name not in names and name not in BUILTIN_COMMANDS)
    return out


def check_rule_tags(root):
    """return findings for a CLAUDE.md rule with no mechanism tag or a tag naming a missing file."""
    path = root / "CLAUDE.md"
    if not path.is_file():
        return []                                          # check_text_file reports the missing file
    lines = path.read_text(encoding="utf-8").splitlines()
    if "## Rules" not in lines:
        return [("CLAUDE.md", 0, "instruction", "no ## Rules section")]
    out = []
    start = lines.index("## Rules") + 1
    for n, line in enumerate(lines[start:], start + 1):
        if line.startswith("## "):
            break
        if not line.startswith("- "):
            continue
        tags = list(TAG_RE.finditer(line))
        if not tags:
            out.append(("CLAUDE.md", n, "instruction", "rule has no mechanism tag"))
        out.extend(("CLAUDE.md", n, "instruction", f"tag names a missing file: {t['path']}")
                   for t in tags if t["path"] and not (root / t["path"]).is_file())
    return out


def check_rule_paths(root):
    """return findings for a rules glob that matches nothing or a governed file outside the globs."""
    out = []
    for path in sorted((root / ".claude" / "rules").glob("*.md")):
        rel = path.relative_to(root).as_posix()
        try:
            data, body = read_frontmatter(path)
        except ValueError:
            continue                                       # no paths: the rule always loads
        covered = set()
        for glob in as_list(data.get("paths")):
            hits = [p for p in root.glob(glob + "/*" if glob.endswith("**") else glob) if p.is_file()]
            if not hits:
                out.append((rel, 0, "instruction", f"paths glob matches no file: {glob}"))
            covered.update(p.relative_to(root).as_posix() for p in hits)
        for line in body:
            if line.startswith("|"):
                line = "|".join(line.split("|")[:-2])       # the last column names the enforcer, not governed code
            out.extend((rel, 0, "instruction", f"names {name}, outside its paths")
                       for name in re.findall(r"`([^`\s]+)`", line)
                       if covered and (root / name).is_file() and name not in covered)
    return out


def check_surfaces(root, skills):
    """return findings for the wider instruction surfaces, and the writing rule on CLAUDE.md and the rules."""
    words = banned_words()
    names = set(skills) | {p.name for p in (root / ".codex" / "skills").glob("*") if p.is_dir()}
    out = [f for rel in surface_files(root, ("CLAUDE.md", ".claude/rules/*.md")) for f in check_writing(root, rel, words)]
    for rel in surface_files(root, WIDE_GLOBS):
        if rel not in PENDING_DELETE:
            out.extend(check_surface(root, rel, names, words))
    return out


def advise(root):
    """return report-only findings for the .codex files."""
    words = banned_words()
    return [f for rel in surface_files(root, ADVISORY_GLOBS) for f in check_writing(root, rel, words)]


def hook_script(root, hook):
    """return the script path a command hook runs, or None if none is named."""
    words = [hook.get("command", "")] + list(hook.get("args", []))
    for word in words:
        for token in str(word).split():
            token = token.strip("'\"")
            if PROJECT_DIR in token:
                return root / token.replace(PROJECT_DIR, "").lstrip("/")
    return None


def check_settings(root):
    """return findings for .claude/settings.json."""
    rel = ".claude/settings.json"
    try:
        data = json.loads((root / rel).read_text(encoding="utf-8"))
    # Source: https://docs.python.org/3/library/json.html (JSONDecodeError subclasses ValueError)
    except (OSError, ValueError) as e:
        return [(rel, 0, "settings", f"not valid JSON: {e}")]
    out = []
    deny = (data.get("permissions") or {}).get("deny", [])
    out.extend((rel, 0, "settings", f"deny entry missing: {d}") for d in DENY_REQUIRED if d not in deny)
    for event, groups in (data.get("hooks") or {}).items():
        for group in groups:
            for hook in group.get("hooks", []):
                kind = hook.get("type")
                if kind != "command":
                    out.append((rel, 0, "settings", f"{event}: hook type '{kind}' is not allowed"))
                    continue
                script = hook_script(root, hook)
                if script is None or not script.is_file():
                    out.append((rel, 0, "settings", f"{event}: hook script does not resolve: {script}"))
    return out + check_required_hooks(root, data)


def matches(matcher, tool):
    """return True if a hook matcher selects the tool; an empty or * matcher selects every tool."""
    if matcher in ("", "*"):
        return True
    try:
        return re.fullmatch(matcher, tool) is not None
    # Source: https://docs.python.org/3/library/re.html#re.error (raised for an invalid pattern)
    except re.error:
        return False


def check_required_hooks(root, data):
    """return findings for each REQUIRED_HOOKS entry that is not registered or misses a tool."""
    rel, out = ".claude/settings.json", []
    for event, script_rel, tools in REQUIRED_HOOKS:
        matchers = [str(group.get("matcher") or "") for group in (data.get("hooks") or {}).get(event, [])
                    if any(hook_script(root, h) == root / script_rel for h in group.get("hooks", []))]
        if not matchers:
            out.append((rel, 0, "settings", f"{event}: {script_rel} is not registered"))
            continue
        missed = [t for t in tools if not any(matches(m, t) for m in matchers)]
        if missed:
            out.append((rel, 0, "settings", f"{event}: {script_rel} matcher misses {', '.join(missed)}"))
    return out


def check_legacy(root):
    """return findings for LEGACY entries that name a missing file or no phase."""
    out = []
    for rel, (phase, _) in sorted(LEGACY.items()):
        if not (root / rel).exists():
            out.append((rel, 0, "legacy", "LEGACY entry names a missing file; delete the entry"))
        if not re.match(r"^C\d$", phase or ""):
            out.append((rel, 0, "legacy", "LEGACY entry has no retiring phase"))
    return out


def check_pending(skills):
    """return findings for PENDING_OWNER entries that name no skill folder or no phase."""
    out = []
    for name, phase in sorted(PENDING_OWNER.items()):
        rel = f".claude/skills/{name}"
        if name not in skills:
            out.append((rel, 0, "pending", "PENDING_OWNER entry names a missing skill; delete the entry"))
        if not re.match(r"^C\d$", phase or ""):
            out.append((rel, 0, "pending", "PENDING_OWNER entry has no phase"))
    return out


def check_shared(skills):
    """return findings for SHARED_OWNERS entries that name no skill folder or fewer than two agents."""
    out = []
    for name, agents in sorted(SHARED_OWNERS.items()):
        rel = f".claude/skills/{name}"
        if name not in skills:
            out.append((rel, 0, "shared", "SHARED_OWNERS entry names a missing skill; delete the entry"))
        if len(agents) < 2:
            out.append((rel, 0, "shared", "SHARED_OWNERS entry names fewer than two agents; use one owner"))
    return out


def check_mutations(root):
    """return findings for check scripts with no mutation row and rows that name a missing file."""
    try:
        entries = json.loads((root / MUTATION_LIST).read_text(encoding="utf-8"))
    # Source: https://docs.python.org/3/library/json.html (JSONDecodeError subclasses ValueError)
    except (OSError, ValueError) as e:
        return [(MUTATION_LIST, 0, "mutations", f"mutation list does not load: {e}")]
    if not isinstance(entries, list) or not entries:
        return [(MUTATION_LIST, 0, "mutations", "mutation list holds no entries")]
    listed = {str(e.get("file")) for e in entries if isinstance(e, dict)}
    out = []
    for pattern in MUTATION_GLOBS:
        for path in sorted(root.glob(pattern)):
            rel = path.relative_to(root).as_posix()
            if rel not in listed:
                out.append((rel, 0, "mutations", f"no mutation in {MUTATION_LIST}; add one whose named test fails"))
    for rel in sorted(listed):
        if not (root / rel).is_file():
            out.append((MUTATION_LIST, 0, "mutations", f"a mutation names a missing file: {rel}"))
    return out


#### driver

def excused(finding):
    """return True if a LEGACY entry excuses this finding."""
    rel, _, check, _ = finding
    for path, (_, checks) in LEGACY.items():
        if check in checks and (rel == path or rel.startswith(path + "/")):
            return True
    return False


def lint(root):
    """return the findings for the Claude layer under root, LEGACY excusals applied."""
    skills = skill_names(root)
    found = (check_agents(root, skills) + check_skills(root) + check_ownership(root, skills)
             + check_instructions(root, skills) + check_rule_tags(root) + check_rule_paths(root)
             + check_surfaces(root, skills) + check_settings(root) + check_mutations(root))
    return [f for f in found if not excused(f)] + check_legacy(root) + check_pending(skills) + check_shared(skills)


def main(argv=None):
    """print findings and return the exit code."""
    ap = argparse.ArgumentParser(description="check the Claude layer against the C1 rules")
    ap.add_argument("--root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parent.parent)
    args = ap.parse_args(argv)
    if not (args.root / ".claude").is_dir():
        print(f"lint could not run: no .claude folder under {args.root}", file=sys.stderr)
        return 2
    findings = lint(args.root)
    for rel, line, check, msg in findings:
        print(f"{rel}:{line} [{check}] {msg}")
    notes = advise(args.root)
    if notes:
        print(f"report only, .codex: {len(notes)} writing finding(s) in {len({n[0] for n in notes})} file(s)")
    print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
