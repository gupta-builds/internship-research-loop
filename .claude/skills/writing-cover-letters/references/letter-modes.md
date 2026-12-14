# Letter modes
`letter_mode` comes from the Applying note and follows the Application Documents Standard (Rules table, the letter row). The Cover Letter Guide in the vault says which tier gets which mode. Every example below is a synthetic example: invented names, facts and numbers, never a source about Anant.

## tailored (tier 1)
Build the letter from three inputs: bank fragments for the experiences, one specific fact about the company for the opening, and Anant's four answers (why this role, which problem, how he would approach it, tone).
- Opening: a company fact from the Program note's Company Information, with its source.
- Body: the experiences chosen for the posting's top requirements.
- Close: restate fit, name the next step, thank the reader.

Synthetic example of an opening: "Your team's public notes on build caching describe moving the nightly run onto spot machines. I spent last summer on a smaller version of that problem." The first sentence needs a source URL or Program note path in the plan.

## bank (tiers 2 and 3)
Assemble the letter from bank fragments plus one hook specific to the company. The hook comes from the posting and the Program note. If the bank has no hook for this kind of company, return needs_input and do not invent one.
- Reuse a bank experience paragraph as written. Rephrasing to the posting's terms is allowed only if the fact is unchanged.
- Anant's four answers matter most for the hook and the tone; if they are missing, ask for them in needs_input.

Synthetic example of the plan line: "Hook: bank fragment `#hook/startup` replaced its first sentence with a fact from the Program note (source: Program note, Company Information)."

## none (the form has no letter field)
Write no letter only when the application form has no letter field or cannot accept one. Read that from the form when the application is made, never from the tier. A form that marks the letter optional is not `none`: work as `tailored` for tier 1 and `bank` for tiers 2 and 3, and say in the plan that the form was read.

Synthetic example of the plan line: "letter_mode none, because the application form has no letter field and no upload that accepts one."

## Until the bank exists
Whether the form marks the letter optional or required, write one tailored letter from a real story or experience that Anant states in the session, and have him approve it. The drafter asks through needs_input and the main session puts the question to Anant. Reusing wording from the two seed letters in the vault needs his review: they are discussion seeds for the bank, not sources.
