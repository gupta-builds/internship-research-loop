---
created: 2026-09-06
type: reference
tags: [internship-research-loop, reviewing-code-changes, example]
---

# Worked example: check_conventions.py catching real violations

Synthetic example. The diff below is invented and used only to show what the script catches and how the final report reads. The script was run for real against `core/relevance.py` with two planted problems:

```diff
+# New rule, added without a citation
+SUSPICIOUS_TOKENS = {"contract-to-hire"}
+
+import openai
+
+def call_llm(prompt):
+    return openai.ChatCompletion.create(messages=[{"role": "user", "content": prompt}])
```

Real script output:

```
## check_conventions.py: core/relevance.py

[FLAG] 1. Zero-LLM in unattended path -- core/relevance.py:6 -- matches LLM-signal pattern `\bimport\s+openai\b`: import openai
[FLAG] 4. Cited real data -- core/relevance.py:4 -- new rule/constant with no nearby date or 'confirmed/observed/real' citation: SUSPICIOUS_TOKENS = {"contract-to-hire"}

2 FLAG (likely real violation, confirm before shipping), 0 NOTE (needs human judgment, not automatically a violation).
```

The same addition, fixed (cited, no LLM import):

```diff
+# Confirmed against 3 live postings 2026-09-06 (Acme, Beta Corp, Gamma Inc)
+SUSPICIOUS_TOKENS = {"contract-to-hire"}
```

```
## check_conventions.py: core/relevance.py

No mechanical findings across all four checks on the files touched.
```

## The report for the first diff (synthetic example)

An LLM call in the unattended path is a BLOCK, so the first line is the verdict and the findings follow:

```
VERDICT: BLOCK
core/relevance.py:6 | 1 zero-LLM | imports openai in the unattended path, so the hourly run would call an LLM | remove the import and write the rule as a regex
core/relevance.py:4 | 4 cited real data | SUSPICIOUS_TOKENS has no posting or date behind it | add a comment naming the postings checked and the date
Ran check_conventions.py --against origin/master, git log --merges (empty), the protected-file and bot-path diffs (empty); read core/relevance.py in full.
```

The same diff with only the second finding would be `VERDICT: REVISE`. A diff with no finding would be `VERDICT: PASS`, with the closing line still naming what was run.

## What this demonstrates

- **FLAG** means the script found a real pattern match. Treat it as a likely violation to confirm, not a maybe.
- **NOTE** (checks 2 and 3) means the script found something shaped like a possible violation, or touched a file where one is possible, and a person or model must read the logic. The script narrows the search and does not replace judgment there.
- **No findings** still leaves checks 2 and 3 to a manual read. A clean run proves checks 1 and 4 only.
- The script never covers the branch, protected-file or mutation-row checks. Those come from the git commands in the skill's workflow.
