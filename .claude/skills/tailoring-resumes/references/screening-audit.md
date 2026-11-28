# Screening self-audit

A real screening tool's scoring logic sits in the HackerRank Hiring-Agent Scoring Rubric note, in the vault folder `20_Progress/Internship/Building System/V0/`. The Application Documents Standard (Rules, the self-audit row) says to hold each plan against it. The rubric is a checklist for you to read, not a tool to run and not a score to chase. Read the rubric note for the weights and the bonus list; this file does not copy them.

## The four items to answer in the plan
1. Personal repos are not open source. Does any line call a solo repo "open source" or "contributions"? Only work in someone else's project is that. Fix the wording or leave the line out.
2. Every project has a link. Does each selected project bullet or its heading carry a working link in the bank? A project with no link, or a link you cannot confirm, goes in the plan as "link not confirmed" so Anant can check it.
3. No project is tutorial-shaped. Does a selected project read like a todo list, a calculator, a weather app or basic CRUD, or carry a generic name? If so, drop it from the plan or say it is the weakest line and why it stays.
4. Portfolio and LinkedIn. When the bank's Header lists a portfolio site or a LinkedIn profile, make sure the plan keeps them. If the bank lists neither, do not add one. Say "none listed".

## What no script checks
`evidence_check.py` and `verify_docx.py` never look at these. A link can be present and dead, and a project can be present and tutorial-shaped. You read the bank and answer each item in words. You have no web tool, so a link is "present" or "absent", never "working". Say so.

## What closes a gap
Real work closes a gap, never a line. If the audit shows a weakness (no outside project, no link), report it under Gaps and needs_input and leave the resume alone. The vault's rubric note is a source about what a screener tends to weigh, not about any one company's tool.
