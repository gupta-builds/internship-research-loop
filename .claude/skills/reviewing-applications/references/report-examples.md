# Report examples and the verdict check
Every report below is a synthetic example. The names, files and facts are invented.

## The check
`python3 .claude/hooks/verdict_check.py --file <report>` reads the first non-empty line. It exits 0 when that line is `VERDICT: PASS`, `VERDICT: REVISE` or `VERDICT: BLOCK`. It exits 2, with a message, when the line is anything else (a preamble, a heading, no verdict) or when the file cannot be read. The reviewer agent runs the same script as a hook on its final report, so a report that starts with a sentence is rejected and must be returned again.

Run once in the build session:
- A file holding only `VERDICT: PASS`: exit 0.
- A file whose first line is `The draft looks fine.` and whose second line is `VERDICT: PASS`: exit 2, with the message `Report rejected. The first line must be 'VERDICT: PASS', 'VERDICT: REVISE' or 'VERDICT: BLOCK', then the findings. Return it again in that shape.`
- A path that does not exist: exit 2, `VALIDATOR NOT RUN: cannot read <path> (No such file or directory)`.

## PASS
```text
VERDICT: PASS
No issues found. Checked: evidence_check.py and humanizer_check.py on the letter (both exit 0); the letter against letter_mode bank; every posting requirement against the plan.
Script output:
0 finding(s); checked 3 numbers, 1 dates, 4 entities, 2 skills, 0 urls; 0 accepted by --allow, 1 by --jd (exit 0)
0 blocking, 0 warning finding(s) (exit 0)
```

## REVISE
```text
VERDICT: REVISE
Findings:
1. letter, line 5: "I led the build migration". The source line 12 says "helped move builds to the new runner". The verb is stronger than the source. Fix: use the source's verb. Reason: grounding.
2. followup, line 3: "Hi team,". The greeting has no personal name. Fix: use the recipient's first name from the Contact note. Reason: outreach.
Ledger check: none unsourced.
needs_input: none.
Script output: (pasted unedited, with exit codes)
```

## BLOCK
```text
VERDICT: BLOCK
Findings:
1. letter, line 2: "I ran the platform for 4 years". No source line holds this number or role. The posting line 9 says the team is "four years old". The claim about Anant came from the posting. Fix: delete the sentence and log a gap. Reason: grounding.
Ledger check: the sentence above.
needs_input: whether Anant has any platform work to cite.
Script output: (pasted unedited, with exit codes)
```

## Finding shape
Each finding names the draft, the line, the quoted claim, what breaks, the fix in one clause and a reason. A finding with no source line you opened is not reported. A hunch goes nowhere.
