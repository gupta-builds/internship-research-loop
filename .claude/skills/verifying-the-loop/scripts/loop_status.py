"""
internship-research-loop: the five loop checks the loop-verifier agent reads (C5)
Topic: report the pipeline's live state from commands this script runs, never from memory.

Usage: python3 .claude/skills/verifying-the-loop/scripts/loop_status.py [--root PATH] [--limit N] [--skip-tests]
Checks, in order: 1 the test suite; 2 the last N runs of each workflow (`gh run list`);
3 the vault's dossier count against the last run log record; 4 the dossier manifest against
the vault; 5 open issues mapped to the code's filing triggers (`gh issue list`).
Each section prints what was found, or `NOT RUN: <reason>`. Reads and runs read-only
commands only; writes nothing. Exit 0 nothing flagged, 1 a check flagged something or could
not run, 2 the root is not this repo.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[4]
REPO = "gupta-builds/internship-research-loop"
WORKFLOWS = ("run.yml", "recheck.yml", "revalidate.yml", "test.yml")
# vault_writer/writer.py DOSSIER_SUBPATH and core/classify.py BUCKET_FOLDERS, read 2026-11-28;
# run_pipeline.count_dossiers_by_bucket counts *.md directly in these four folders
DOSSIERS = "10_Areas/Career/Internships/List/Dossiers"
BUCKETS = ("1 - AI & ML", "2 - Fullstack", "3 - CyS & Finance", "Other")
# issue titles at the issue_fn and file_github_issue call sites, read 2026-11-28
TRIGGERS = (
    (r"^Hard-paused: run\.yml disabled", "run_pipeline.py: capacity hard pause"),
    (r"^Run halted \(", "run_pipeline.py: schema drift or fetch halt"),
    (r": filter_match_count stuck at 0", "run_pipeline.py: zero-match streak"),
    (r"^Bucket '.*' at/over its", "run_pipeline.py: bucket capacity"),
    (r"^Total dossier count crossed", "run_pipeline.py: global capacity"),
    (r"^Jarvis push failed at", "run_pipeline.py: Jarvis push failure"),
    (r"^Write-gate rejected", "run_pipeline.py: systemic write-gate rejection"),
    (r"^Recheck halted: mass-move brake", "recheck.py: mass-move brake"),
    (r"^Recheck push to Jarvis failed", "recheck.py: push failure"),
    (r"^Revalidate: ", "revalidate.py: regressions"),
    (r"^\d+ new dossier\(s\) ready for /promote", ".github/workflows/run.yml: dossier-ready notice"),
)


def run_cmd(cmd, cwd, timeout=120):
    """return (exit code, stdout, stderr) of a command, or (None, '', reason) if it cannot start."""
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    # Source: https://docs.python.org/3/library/subprocess.html (run raises TimeoutExpired)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "", str(e)
    return r.returncode, r.stdout, r.stderr


#### the five checks: each returns (lines, flagged)

def check_tests(root, skip):
    """run the suite and report its last line."""
    if skip:
        return ["NOT RUN: --skip-tests was given"], True
    code, out, err = run_cmd([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], root, timeout=900)
    if code is None:
        return [f"NOT RUN: {err}"], True
    last = (out.strip().splitlines() or [""])[-1]
    return [f"pytest exit {code}: {last}"], code != 0


def check_workflows(root, limit):
    """count the conclusions of each workflow's last runs."""
    lines, flagged = [], False
    for wf in WORKFLOWS:
        code, out, err = run_cmd(["gh", "run", "list", "--repo", REPO, "--workflow", wf, "--limit", str(limit),
                                  "--json", "databaseId,status,conclusion,createdAt"], root)
        if code != 0:
            lines.append(f"{wf}: NOT RUN: gh exited {code} ({err.strip()[:120]})")
            flagged = True
            continue
        runs = json.loads(out or "[]")
        tally = {}
        for r in runs:
            key = r.get("conclusion") or r.get("status") or "unknown"
            tally[key] = tally.get(key, 0) + 1
        failed = [str(r["databaseId"]) for r in runs if r.get("conclusion") == "failure"]
        counts = ", ".join(f"{n} {k}" for k, n in sorted(tally.items())) or "no runs"
        lines.append(f"{wf}: {len(runs)} runs: {counts}" + (f" | failed: {', '.join(failed)}" if failed else ""))
        flagged = flagged or bool(failed)
    return lines, flagged


def last_record(root, name):
    """return the last JSON record of a log file, or raise ValueError."""
    rows = (root / "logs" / name).read_text(encoding="utf-8").strip().splitlines()
    if not rows:
        raise ValueError(f"logs/{name} is empty")
    return json.loads(rows[-1])


def vault_dossiers(vault):
    """return the vault-relative paths of the dossiers in the four bucket folders."""
    found = []
    for bucket in BUCKETS:
        folder = vault / DOSSIERS / bucket
        if folder.is_dir():
            found.extend(f"{DOSSIERS}/{bucket}/{p.name}" for p in folder.glob("*.md"))
    return found


def check_counts(root, vault):
    """compare the vault's dossier count with the last run record's dossier_total."""
    try:
        record = last_record(root, "runs.jsonl")
    except (OSError, ValueError) as e:
        return [f"NOT RUN: {e}"], True
    if vault is None:
        return [f"runs.jsonl last record {record.get('timestamp')}: dossier_total {record.get('dossier_total')}",
                "vault: NOT RUN: JARVIS_DIR is not set to a folder"], True
    have = len(vault_dossiers(vault))
    want = record.get("dossier_total")
    return [f"runs.jsonl last record {record.get('timestamp')}: dossier_total {want}, written {record.get('written_count')}, "
            f"halted {record.get('halted')}",
            f"vault {DOSSIERS} (four bucket folders): {have} dossier(s); match: {'yes' if have == want else 'no'}"
            ], have != want


def check_manifest(root, vault):
    """compare state/dossier_uids.json paths and state/seen_ids.json with the vault."""
    try:
        manifest = json.loads((root / "state/dossier_uids.json").read_text(encoding="utf-8"))
        seen = json.loads((root / "state/seen_ids.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"NOT RUN: {e}"], True
    lines = [f"seen_ids: {len(seen)}; manifest entries: {len(manifest)}"]
    if vault is None:
        return lines + ["vault: NOT RUN: JARVIS_DIR is not set to a folder"], True
    on_disk = set(vault_dossiers(vault))
    missing = sorted(p for p in manifest if p.startswith(DOSSIERS) and p not in on_disk
                     and not (vault / p).is_file())
    untracked = sorted(on_disk - set(manifest))
    lines.append(f"manifest paths missing in the vault: {len(missing)}" + (f" (first: {missing[0]})" if missing else ""))
    lines.append(f"vault dossiers not in the manifest: {len(untracked)}" + (f" (first: {untracked[0]})" if untracked else ""))
    return lines, bool(missing or untracked)


def check_issues(root):
    """map each open issue's title to the filing trigger it matches, or UNMAPPED."""
    code, out, err = run_cmd(["gh", "issue", "list", "--repo", REPO, "--state", "open", "--limit", "100",
                              "--json", "number,title"], root)
    if code != 0:
        return [f"NOT RUN: gh exited {code} ({err.strip()[:120]})"], True
    issues = json.loads(out or "[]")
    lines, unmapped = [f"open issues: {len(issues)}"], 0
    for issue in issues:
        trigger = next((name for pattern, name in TRIGGERS if re.search(pattern, issue["title"])), None)
        unmapped += trigger is None
        lines.append(f"#{issue['number']} {issue['title'][:90]} -> {trigger or 'UNMAPPED'}")
    return lines, unmapped > 0


def main(argv=None):
    """run the five checks, print them and return the exit code."""
    ap = argparse.ArgumentParser(description="report the loop's live state from five read-only checks")
    ap.add_argument("--root", type=pathlib.Path, default=ROOT)
    ap.add_argument("--limit", type=int, default=10, help="runs per workflow (default 10)")
    ap.add_argument("--skip-tests", action="store_true", help="do not run the test suite")
    args = ap.parse_args(argv)
    if not (args.root / "run_pipeline.py").is_file() or not (args.root / "logs").is_dir():
        print(f"VALIDATOR NOT RUN: {args.root} is not the internship-research-loop repo", file=sys.stderr)
        return 2
    jarvis = os.environ.get("JARVIS_DIR")
    vault = pathlib.Path(jarvis) if jarvis and pathlib.Path(jarvis).is_dir() else None
    sections = (("1. Tests", check_tests(args.root, args.skip_tests)),
                ("2. Workflows", check_workflows(args.root, args.limit)),
                ("3. Dossier counts", check_counts(args.root, vault)),
                ("4. Manifest and seen_ids", check_manifest(args.root, vault)),
                ("5. Open issues", check_issues(args.root)))
    flagged = []
    for title, (lines, flag) in sections:
        print(f"## {title}")
        for line in lines:
            print(line)
        if flag:
            flagged.append(title.split(". ", 1)[1])
    print(f"flagged: {', '.join(flagged) if flagged else 'none'}")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main())
