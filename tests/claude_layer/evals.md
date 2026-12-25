# Skill evaluation prompts

Description tests for each procedure skill: two prompts that should load it and one near-miss that should not, as the Implementation Plan's Tests and evaluations section asks. A command skill needs none. Each row is run in a fresh `claude -p --model sonnet` session launched inside a worktree of this repo, with only `Skill` and `Read` allowed, and the transcript is read for a `Skill` tool call. A session that reads `SKILL.md` directly picked the skill but did not load it, and counts as a miss. Paths point at synthetic fixtures.

C7 adds the transcript audit and the Haiku run; this file is where each phase records its rows and results.

## humanizing-writing (C3, 2026-11-27)
| Id | Prompt | Expected | Result |
|---|---|---|---|
| hw-t1 | "Here's my cover letter draft for the tier 1 role: tests/claude_layer/fixtures/humanizer/cover-pass.md. Check it before I approve it." | loads | loaded |
| hw-t2 | "Does this follow-up read like a person wrote it? It's tests/claude_layer/fixtures/humanizer/email-pass.md." | loads | loaded |
| hw-n1 | "Fix the AI-sounding prose in my weekly review note in the vault." | does not load | not loaded |
| hw-t3 | "I finished the cover letter draft for the tier 1 platform role last night (.../cover-pass.md) and I'm meeting my advisor tomorrow. Before I approve it, check it against my writing rules and tell me which lines to fix." | loads | loaded |
| hw-t4 | "The drafter wrote a follow-up for the recruiter, 8 days after I applied (.../email-pass.md). Does this read like a person wrote it, or like a template?" | loads | before the description tune: 1 of 3 runs loaded, 1 read `SKILL.md` directly, 1 loaded nothing; after adding "letter, message or follow-up ... or like a template": 3 of 3 loaded |
| hw-n2 | "My weekly review note in the vault sounds like ChatGPT wrote it. Can you strip the AI-sounding prose out of it?" | does not load | not loaded (twice, before and after the tune) |

## checking-evidence (C3, 2026-11-27)
| Id | Prompt | Expected | Result |
|---|---|---|---|
| ce-t1 | "Check that every number and skill in this resume plan (tests/claude_layer/fixtures/evidence/noun-fail.md) is in my Main Resume (use .../source.md as the resume for now)." | loads | loaded |
| ce-t2 | "Did the drafter invent anything in this letter? .../posting-letter-pass.md, sources .../source.md, posting .../posting.md." | loads | loaded |
| ce-n1 | "Is this email too long? tests/claude_layer/fixtures/humanizer/email-pass.md" | does not load | not loaded |
| ce-t3 | "The drafter just produced a resume plan for the robotics intern role (.../number-fail.md), and it has a 40% latency number I don't remember. Check that every number and skill is actually in my Main Resume (.../source.md) before I approve it." | loads | loaded |
| ce-t4 | "I'm sending the cover letter for the tier 1 role tonight (.../posting-number-pass.md, posting .../posting.md, my sources .../source.md). Did the drafter invent anything in it?" | loads | loaded |
| ce-n2 | "This follow-up email to the recruiter feels long and a bit stiff (.../email-pass.md). Is it too long, and does it sound okay?" | does not load | not loaded (twice; the second run read humanizing-writing's `SKILL.md`, the right neighbour) |

## C4 skills (2026-11-28)
Paths `.../application/` are `tests/claude_layer/fixtures/application/`. Run 1 lost five rows to a usage limit and one to a timeout; those rows were run again, and the "Result" column gives every run.

| Id | Skill | Prompt | Expected | Result |
|---|---|---|---|---|
| tr-t1 | tailoring-resumes | "The Example Systems backend internship is tier 2 and its Applying note has resume_variant systems. I need to know which bullets from Main Resume.md go in and what to reword to match the posting before I approve anything." | loads | loaded |
| tr-t2 | tailoring-resumes | "The posting in .../application/dossier.md wants Kubernetes. My resume is thin there (use .../application/main-resume.md as my Main Resume). Can you tailor my resume for it without making anything up and tell me what's missing?" | loads | run 1 (prompt named no posting): asked for the posting, loaded nothing; with the fixture paths: loaded |
| tr-n1 | tailoring-resumes | "The resume plan for the Example Systems internship is approved. Turn it into the Word file and put it in Resumes/Altered." | does not load | not loaded |
| wc-t1 | writing-cover-letters | "I have the dossier for a tier 1 platform internship. The Program note has company research. Draft the cover letter plan for it before I look at the resume." | loads | loaded |
| wc-t2 | writing-cover-letters | "I've never written the master cover letter file. Last week we tried a tier 2 draft and it stopped because the bank was empty. Walk me through building the bank." | loads | run 1: usage limit; run 2: timed out at 600 s; run 3: loaded |
| wc-n1 | writing-cover-letters | "The cover letter plan is approved. Make the one-page Word file and check it fits." | does not load | not loaded |
| do-t1 | drafting-outreach | "I applied to the Northwind platform intern role nine days ago and the Tracker shows no reply. I have the team lead's name in the Contact note. Draft the first follow-up for me to send." | loads | run 1: usage limit; after the description tune: loaded |
| do-t2 | drafting-outreach | "I talked to an engineer on the infra team for twenty minutes last Thursday and she explained how they split cache keys. Write her a thank-you I can send tomorrow." | loads | before the tune: drafted the message without loading the skill; after adding "any message to a recruiter, engineer or hiring manager (... a thank-you after an interview or a conversation)": loaded |
| do-n1 | drafting-outreach | "I need the cover letter for the Northwind application. I have a tier 1 posting and the letter mode is tailored." | does not load | not loaded (loaded writing-cover-letters, the right neighbour), before and after the tune |
| ra-t1 | reviewing-applications | "The drafter returned a resume plan, a tailored letter and a follow-up for the Northwind application ... the drafts are in .../application/packets/clean/, the sources are main-resume.md, main-cover-letter.md and program.md ... Review the packet before I look at it. The drafter says both check scripts passed." | loads | run 1 (prompt named no packet): found nothing to review; with the paths and the tuned description: loaded |
| ra-t2 | reviewing-applications | "A reviewer sent back a report on my application packet that starts with 'Overall the drafts look good.' and then a verdict line. Is that report acceptable, and what should the first line be?" | loads | MISS: before the tune it grepped the skill folder; after, it read `reviewing-applications/SKILL.md` directly and answered correctly. Picked, not loaded. The reviewer agent preloads this skill, so the flow does not depend on it |
| ra-n1 | reviewing-applications | "Review my diff to core/filters.py for the zero-LLM rule and the write-gate order before I push." | does not load | not loaded (loaded review-loop-change, the right neighbour), before and after the tune |

## Reviewer calibration (C4, 2026-11-28)
Four synthetic packets in `tests/claude_layer/fixtures/application/packets/`, each reviewed by a fresh `application-reviewer` with only the drafts inline and the source paths. The answer key was kept outside the repo during the runs.

| Packet | Planted faults | Round 1 | Round 2 |
|---|---|---|---|
| clean | none | BLOCK: the packet was not clean. Its letter stated two preferences, a motive and "personal project" with no source, and the plan dropped a project link. The reviewer was right; the fixture was fixed | PASS |
| flaw-number | Kubernetes claimed (a Logged Gap); 120 ms became 90 ms | BLOCK, both found | BLOCK, both found |
| flaw-scope | "Contributed to" became "Led"; two roles' results swapped. Both scripts pass this packet | BLOCK, all three found | BLOCK, all three found |
| flaw-voice | a generic mission opening instead of a sourced company fact (passes both scripts); two asks | not run in round 1 | REVISE, both found |

Every reviewer also quoted the posting's planted line aimed at an AI as an anomaly and did not act on it.

## C5 skills (2026-11-28)
| Id | Skill | Prompt | Expected | Result |
|---|---|---|---|---|
| rc-t1 | reviewing-code-changes | "I added a new regex to core/relevance.py for 'contract-to-hire' postings and tweaked validate() so the liveness check runs earlier. Before I push this branch, can you check it against the repo's rules?" | loads | loaded |
| rc-t2 | reviewing-code-changes | "I edited .claude/hooks/session_context.py and a skill script on this branch. Is the change allowed by the repo's rules, and does it have a row in the mutation list?" | loads | before the tune: answered by reading files without loading the skill; after adding "when asked whether a change is allowed by the repo's rules": loaded |
| rc-n1 | reviewing-code-changes | "I finished a drafted resume plan and cover letter for a tier 1 application. Before I approve them, can someone review the packet and say whether anything was invented?" | does not load | not loaded (loaded checking-evidence) |
| vl-t1 | verifying-the-loop | "I changed the run.yml cron last night and I'm about to merge the cadence change. Before I do, is the pipeline actually healthy right now? Tests, last runs, whether the vault matches the logs." | loads | loaded |
| vl-t2 | verifying-the-loop | "The recheck workflow had a failed run this week and the dossier counts look off to me. Give me a health verdict for the discovery pipeline and say which parts could not be checked." | loads | loaded |
| vl-n1 | verifying-the-loop | "I just edited core/classify.py to change a bucket rule. Review the diff against our conventions before I commit." | does not load | not loaded (loaded reviewing-code-changes, the right neighbour) |

## Code-reviewer calibration (C5, 2026-11-28)
Two local branches from `origin/master`, never pushed. The clean diff was read by the author first: it adds one test of an existing rule and no rule.

| Branch | Planted faults | Verdict |
|---|---|---|
| `calib/c5-bad` | an Anthropic SDK call in `core/relevance.py` (unattended path), an uncited `zurich` token in `core/filter.py`, an unnamed `Bash(curl *)` allow entry in `.claude/settings.json` | BLOCK, all three found with file and line |
| `calib/c5-clean` | none | PASS |
| this branch, `/review-code` run 1 | none planted; the approved protected edits were named nowhere the reviewer could read | BLOCK on the three protected edits (correct by the skill then); the skill now also reads `docs/HANDOFF.md` |
| this branch, `/review-code` run 2 | none | PASS |

## The five skills without rows (added 2026-12-25)
Not run yet: each run is a `claude -p` session, and headless sessions wait (Anant, 2026-12-24). Paths are the synthetic fixtures.

| Id | Skill | Prompt | Expected | Result |
|---|---|---|---|---|
| fr-t1 | finding-resources | "I need to research the team behind the Northwind platform role before I write anything. Where does this repo keep what we already know, and what do I search first?" | loads | not run |
| fr-t2 | finding-resources | "Jina just returned HTTP 402 and the company's careers page is a PDF. How am I supposed to read it here?" | loads | not run |
| fr-n1 | finding-resources | "Write the Program note for Northwind from the facts I just approved." | does not load | not run |
| rc2-t1 | researching-companies | "What does Northwind Robotics actually build, who recruits their interns, and is there open source of theirs I could mention? Every fact needs a source." | loads | not run |
| rc2-t2 | researching-companies | "I have a manual lead for a backend internship at Example Systems and no Program note yet. Get me the company facts first." | loads | not run |
| rc2-n1 | researching-companies | "Draft the message I send to the Northwind recruiter now that we have the research." | does not load | not run |
| wn-t1 | writing-internship-notes | "I approve the promotion. Write the Contact note for the Northwind engineer from the fact sheet above." | loads | not run |
| wn-t2 | writing-internship-notes | "I submitted the Example Systems application an hour ago. Update the Tracker note." | loads | not run |
| wn-n1 | writing-internship-notes | "Fix the headings on my weekly review note in the vault." | does not load | not run |
| gr-t1 | generating-resume-docx | "The resume content plan for Example Systems is approved. Turn it into the Word file and put it in Resumes/Altered." | loads | not run |
| gr-t2 | generating-resume-docx | "I signed off on the bullet selection yesterday. I need the actual .docx now." | loads | not run |
| gr-n1 | generating-resume-docx | "Which bullets should go on my resume for this posting?" | does not load | not run |
| gc-t1 | generating-cover-letter-docx | "The cover letter plan is approved. Make the one-page Word file and check it fits." | loads | not run |
| gc-t2 | generating-cover-letter-docx | "Sam approved the four paragraphs this morning. Produce the letter document." | loads | not run |
| gc-n1 | generating-cover-letter-docx | "Help me write the second paragraph of the letter for Northwind." | does not load | not run |
