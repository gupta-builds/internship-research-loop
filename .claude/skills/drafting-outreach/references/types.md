# The four outreach types
Mimic (`10_Areas/Career/Internships/Contacts/Mimic.md`) holds the templates. This file says when each applies, what the proof point and the ask are, and shows one synthetic example. Every example below is a synthetic example with invented names and facts. None is a fact about Anant.

## Where the limits live
Word, ask, greeting and subject limits are in `.claude/skills/humanizing-writing/scripts/data/limits.json`, and `.claude/skills/humanizing-writing/references/limits.md` says who owns each. Read those, not this file. They are working heuristics, not measured rules. If a draft must break one, say why in the report and leave the decision to Anant. Never edit `limits.json` to make a draft pass.

## First contact
- When: a cold message to a person on the team, before or just after applying.
- Shape: one specific reference to their work, one proof point, one small ask.
- Ask: a short conversation about one named topic, not a job.

Synthetic example, invented text:
```text
Subject: Your build-cache talk and a student queue

Hi Sam,

I read your talk on caching test builds between runs. I built a small queue at a campus lab that split a long build across idle machines, and my first retry rule hid a bug for a week. Would you have fifteen minutes to tell me how your team decides what is safe to cache?

Thanks,
Jordan
```

## Application follow-up
- When: seven days after `date_applied`, and again at fourteen. No third.
- Shape: lead with value, state the role and the date applied, offer one useful detail. Add no claim that the first message did not make.
- Ask: where the application stands, or whether more detail would help.

Synthetic example, invented text:
```text
Subject: Platform intern application, applied June 3

Hi Sam,

I applied for the platform intern role on June 3. Since then I read your team's post on build caching, and I wrote up how the retry rule from my first message changed. Would it help if I sent that note?

Thanks,
Jordan
```

## Referral request
- When: only after a real conversation with the person. Otherwise use first contact.
- Shape: name the conversation and its topic, then ask to be pointed to the right recruiter or referred.
- Ask: one, the referral or the pointer, never both.

Synthetic example, invented text:
```text
Hi Sam,

I am pursuing the platform intern role and kept thinking about our talk on cache invalidation. Would you be comfortable pointing me to the right recruiter?

Thanks,
Jordan
```

## After the interview
- When: within a day of the interview.
- Shape: name one point from the conversation and what it clarified. The thanks is part of the message, not the whole of it.
- Ask: none. The script counts a request phrase as an ask, so do not close with one.

Synthetic example, invented text:
```text
Subject: Thanks for the conversation

Hi Sam,

Thank you for explaining how the team separates cache keys from build inputs. It made the retry bug from my queue make sense. I appreciated the time.

Jordan
```

## Checks on every example
The four examples pass `humanizer_check.py` for their kind. They were not run through `evidence_check.py`, because they hold no real source. Run both scripts on a real draft against Anant's real sources.
