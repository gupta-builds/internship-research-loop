# Verdict template

Fill every line. Copy script lines inside quotes; do not paraphrase a number.

```
# Loop check <YYYY-MM-DD> at commit <short sha>
Exit code: <0, 1 or 2>
1. Tests: <the script's line, or NOT RUN and its reason>
2. Workflows: <one line per workflow; failed run ids; NOT RUN lines>
3. Dossier counts: <both lines>
4. Manifest and seen_ids: <the three lines>
5. Open issues: <open count; mapped failure issues first; number of UNMAPPED>
flagged: <copied from the last line>

VERDICT: <HEALTHY, DEGRADED or BROKEN>
<one paragraph. Each sentence names the printed line it rests on. State which rule in the skill chose the word. List each NOT RUN section as unchecked.>
```

## Synthetic example
This is an invented example, not a real run.

```
# Loop check 2026-01-05 at commit abc1234
Exit code: 1
1. Tests: "pytest exit 0: 480 passed in 20.00s"
2. Workflows: "run.yml: 10 runs: 10 success"; "recheck.yml: 10 runs: 1 failure, 9 success | failed: 111"
3. Dossier counts: "dossier_total 120, written 1, halted False"; "100 dossier(s); match: no"
4. Manifest and seen_ids: "seen_ids: 300; manifest entries: 120"; "manifest paths missing in the vault: 20"; "vault dossiers not in the manifest: 0"
5. Open issues: 2 open; 0 mapped; 2 UNMAPPED (tracker issues)
flagged: Workflows, Dossier counts, Manifest and seen_ids

VERDICT: DEGRADED
The tests passed and the last run record is not halted, so no BROKEN condition applies. recheck.yml has one failed run (111) and the vault holds 100 dossiers against a dossier_total of 120, with 20 manifest paths missing, which matches the 20-dossier gap. I did not check why those files are gone. seen_ids being larger than the vault is the 2026-07-18 baseline and is not counted.
```
