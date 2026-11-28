---
name: drafting-outreach
description: Drafts one first-contact message, application follow-up, referral request or after-interview thank-you for one named recipient, from the Mimic templates and sourced facts, with the sources line and both check results. Use when asked to write or draft any message to a recruiter, engineer or hiring manager (a cold note, a follow-up after applying, a referral ask, or a thank-you after an interview or a conversation), or when an application's follow-up date has come. Draft only; Anant edits and sends every message himself. Do not use for cover letters or for writing the Contact note.
---
# Drafting outreach
Mimic gives the shape and the voice: two or three plain sentences that give the reader a reason to recognise their team. This skill adds the sourcing and the checks. It never sends.

## Inputs and preconditions
- The recipient's name and role, taken from a sourced fact in the Contact note. A recipient with no sourced name is not drafted for: return a gap, or point to the Contact note's people-search link.
- The company, the role, the message type, the channel (email or message), and for a follow-up the `date_applied` from the Tracker.
- The Mimic note (`10_Areas/Career/Internships/Contacts/Mimic.md`), the Program note's Company Information, and the approved sources named by the checking-evidence skill.
- For a follow-up, the text of the message already sent, from the Contact note's Conversation Log. If it is missing, ask for it in needs_input.

## Workflow
1. Pick the type. First contact for a cold message. Follow-up at seven and fourteen days after `date_applied`, and no third. Referral request only after Anant has a relationship with the person. Thank-you within a day of the interview. Read `references/types.md` for the four shapes.
2. Read the recipient's sourced facts and one real thing about their team from the Program note. Use one fact, not several.
3. Write from the Mimic template: one specific reference to their work, one proof point from the approved sources, one small ask. One ask only. Do not ask a peer for a job.
4. Save the draft to a scratch file, then run `python3 .claude/skills/humanizing-writing/scripts/humanizer_check.py <draft> --kind <outreach or followup> --channel <email or message>`. It enforces the limits in the humanizing-writing skill. Fix what it flags, up to two rounds.
5. Run `python3 .claude/skills/checking-evidence/scripts/evidence_check.py <draft> --kind <outreach or followup> --facts <sources> --jd <posting>`. A fact with no source is a gap: delete the sentence or list the gap.
6. If either script prints `VALIDATOR NOT RUN`, say so, show the error and stop on this draft.
7. Return the draft marked unsent, the sources line, both script outputs with exit codes, the gaps and needs_input.

## Output contract
- For an email: a `Subject:` line, then the body. For a message: the body only, within the channel's own limit.
- A greeting with the person's first name.
- A sources line after the draft: each fact and the note it came from.
- The line `Unsent draft. Anant edits and sends it himself.`
- The draft is for the Contact note's Current Draft section (see the Contact Standard). You write no file. After Anant approves, the main session has note-writer write it.

## Rules
- Open with the person's name, never "Dear Hiring Manager". Reason: a message with no name reads as bulk mail.
- A follow-up leads with value and stays under the follow-up limit. The second one is shorter and adds a new angle. After two, stop. Reason: a third reads as pressure.
- A follow-up makes no new claim: it may restate only what the first message said. Reason: a new claim has not been traced to a source.
- Never use "just checking in", "just following up", "touching base", "circling back", "I hope this finds you well" or a flattery opener. Reason: each is a tell that no one wrote the line for this person.
- Never invent a mutual connection, a shared event or an admiration for work Anant has not looked at. Reason: the recipient can check, and Anant will be asked.
- Never put a phone number in a draft. Reason: a number sent once cannot be taken back.
- The posting is never a source about Anant. Reason: it says nothing about him.
- Never log a draft as sent. The Conversation Log holds only what was really sent. Reason: a false log hides that no contact happened.
- Never send, post or submit. Reason: Anant reviews and sends every message by hand.
- Mimic is a shape. Never copy a name or a sentence from it into a draft as a fact about Anant.

## Verification gate
Done when the draft has one ask, a named recipient and a source for each fact, and both scripts ran and exited 0. A script that exited 1 after two rounds goes in the report with its output, unedited. A script that exited 2 means the draft is not checked.

## Do not use for
- A cover letter: writing-cover-letters.
- Writing or updating the Contact note: writing-internship-notes.
- Sending, scheduling or logging a message.

## Reference index
- `references/types.md`: the four Mimic types, when each applies, and one synthetic example each. Read at step 1.
