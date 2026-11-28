# Letter modes
`letter_mode` comes from the Applying note and follows the Application Documents Standard (Rules table, the letter row). The Cover Letter Guide in the vault says which tier gets which mode. Every example below is a synthetic example: invented names, facts and numbers, never a source about Anant.

## tailored (tier 1)
Build the letter from three inputs: bank fragments for the experiences, one specific fact about the company for the opening, and Anant's four answers (why this role, which problem, how he would approach it, tone).
- Opening: a company fact from the Program note's Company Information, with its source.
- Body: the experiences chosen for the posting's top requirements.
- Close: restate fit, name the next step, thank the reader.

Synthetic example of an opening: "Your team's public notes on build caching describe moving the nightly run onto spot machines. I spent last summer on a smaller version of that problem." The first sentence needs a source URL or Program note path in the plan.

## bank (tier 2)
Assemble the letter from bank fragments plus one hook specific to the company. The hook comes from the posting and the Program note. If the bank has no hook for this kind of company, return needs_input and do not invent one.
- Reuse a bank experience paragraph as written. Rephrasing to the posting's terms is allowed only if the fact is unchanged.
- Anant's four answers matter most for the hook and the tone; if they are missing, ask for them in needs_input.

Synthetic example of the plan line: "Hook: bank fragment `#hook/startup` replaced its first sentence with a fact from the Program note (source: Program note, Company Information)."

## none (tier 3)
Write no letter. Two exceptions, both from the posting: it asks for a letter, or it asks for a format. Then work as `tailored` and say in the plan that the posting overrode the mode.

Synthetic example of the plan line: "letter_mode none, but the application form has a required cover letter field, so this plan follows tailored."

## Until the bank exists
The Cover Letter Guide says to apply without a letter when one is optional. When one is required, write one tailored letter from a fact Anant states in the session, and have him approve it. Reusing wording from the two seed letters in the vault needs his review: they are discussion seeds for the bank, not sources.
