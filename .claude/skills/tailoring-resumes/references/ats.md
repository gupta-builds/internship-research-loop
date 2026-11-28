# ATS baseline for a plan

The Application Documents Standard owns the ATS baseline. Read its Rules table, the row that begins "ATS baseline", each time: this file names no limit so it cannot go stale. The vendor and university sources sit in the ATS Research Log note, in the vault folder `20_Progress/Internship/Building System/V0/`.

## What a plan can break
Check the plan against the parts of the baseline that depend on the words you choose:
- Section names stay the familiar ones. A plan never renames Experience, Education or Skills to something clever.
- One date format. Every date in the plan uses the form the bank uses, unchanged.
- Company names carry their legal suffix and job titles are written in full, as the bank writes them. A rephrasing never shortens either.
- The name and a contact detail stay in the body of the document, never in a header or footer. The plan keeps the bank's Header as written.
- Posting terms appear only where they truthfully describe work, and with no keyword count. The log says no primary vendor source supports any count, and a count is advisory at best. Reason: a count invites padding.
- No hidden text, no keyword block, no repeated phrase with no new context.

## What belongs to the DOCX check instead
Layout (one column, no table, text box or image), fonts and size, the text layer, and one page of words are laid down by generating-resume-docx and checked by its `verify_docx.py`. Page count, font size and colour, section names and date format are not checked by that script: someone reads them by eye in the finished file. The plan states how many bullets and roles it keeps, so the main session can judge the length before the build.

## How to answer in the plan
One line per item above: "ok", or the item and the fix. If the Standard's ATS row and this file ever disagree, the Standard wins and you say so in the plan.
