# Reading the output

The script prints five sections, then `flagged:`. A section name appears after `flagged:` when that section found a problem or could not run.

## 1. Tests
- `pytest exit 0: <last line>` means the suite passed. Any other exit code flags the section and is a BROKEN condition.
- `NOT RUN: --skip-tests was given` flags the section. The verdict cannot be HEALTHY.
- `NOT RUN: <error>` means pytest could not start. Quote the error.

## 2. Workflows
One line per workflow: `run.yml`, `recheck.yml`, `revalidate.yml`, `test.yml`. Each shows how many runs were sampled and their conclusions, for example `5 runs: 1 failure, 4 success`, then `| failed: <run ids>`.
- A failed run flags the section. Quote the run ids. The script does not say when a failure happened or whether a later run fixed it; do not claim either without running `gh run view <id>` yourself.
- `<workflow>: NOT RUN: gh exited N` means gh could not list runs (often not signed in).
- `in_progress` or `queued` counts are not failures and not flagged.

## 3. Dossier counts
Two lines: the last `logs/runs.jsonl` record (timestamp, `dossier_total`, `written`, `halted`), then the number of `*.md` files the script found in the four bucket folders of the vault, and `match: yes` or `match: no`.
- The four bucket folders under `10_Areas/Career/Internships/List/Dossiers` are `1 - AI & ML`, `2 - Fullstack`, `3 - CyS & Finance` and `Other`. Other folders there (for example `Viewed`) are not counted.
- `halted True` on the last record is a BROKEN condition.
- `vault: NOT RUN: JARVIS_DIR is not set to a folder` flags the section and the verdict cannot be HEALTHY.

## 4. Manifest and seen_ids
- `seen_ids: N; manifest entries: M` are counts only. `seen_ids` exceeds the vault by design (see below) and is not flagged.
- `manifest paths missing in the vault: N` counts `state/dossier_uids.json` paths with no file in the vault. `vault dossiers not in the manifest: N` counts the reverse. Either number above 0 flags the section. The first example path is printed.
- Known baseline: on 2026-07-18 a manual cleanup deleted 110 dossiers from the vault outside the pipeline and kept their uids in `seen_ids.json`, so the two will never match again. This explains `seen_ids` being larger than the dossier count. It says nothing about the manifest lines.

## 5. Open issues
`open issues: N`, then one line per issue: `#number title -> trigger` or `-> UNMAPPED`. The triggers are the issue titles the code files: capacity hard pause, schema drift or fetch halt, zero-match streak, bucket capacity, global capacity, Jarvis push failure, systemic write-gate rejection, recheck mass-move brake, recheck push failure, revalidate regressions, and the run.yml workflow's dossier-ready notice (`N new dossier(s) ready for /promote`).
- Any mapped issue other than the dossier-ready notice is a failure the pipeline reported about itself. List these first. The dossier-ready notice is good news: count it.
- UNMAPPED is normal for a tracker issue a person filed, and for older notices titled with `/promote-dossier`. Count them; do not list them all.
- The script lists the first 100 open issues.

## Exit codes
0 nothing flagged. 1 something flagged or a section could not run. 2 the `--root` is not this repo: stderr starts `VALIDATOR NOT RUN`, no sections print.
