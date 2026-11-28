# Bank template
`Main Cover Letter.md` lives in the vault at `20_Progress/Internship/Cover Letters/`. Its headings, front matter and status values are in the Application Documents Standard (the cover-letter Spec and the Letter bank section), and its empty scaffold is the vault note Internship Cover Letter Template. Read both before you write or read a bank. This file holds only the fragment shape and the tags.

## Fragment types and tags
| Fragment | Tag | What it is |
|---|---|---|
| Opening hook | `#hook/<company type>` | An opening that fits one kind of company, with a slot for the one fact specific to the company |
| Experience paragraph | `#experience/<theme>` | One project or role, tagged by the posting requirement theme it proves |
| Closing | `#closing/standard` | Restates fit and names the next step |
| Evidence | `#evidence/user-confirmed-<date>` | The date Anant confirmed the fact; `#evidence/needed` means nothing is confirmed yet |

Themes follow the `#skill/<group>` tags already in `Main Resume.md`, so a fragment and a resume bullet can be matched by group. Company types are the ones Anant names in the interview.

## One synthetic fragment
This is a synthetic example. The people, project and numbers are invented.

```
### Experience: build tooling  #experience/systems  #evidence/user-confirmed-2026-01-15
Last summer I split a three-hour nightly build into jobs and wrote a small Python queue that handed them to idle lab machines. The build dropped to forty minutes. (source: Main Resume.md bullet, project note path)
```

## A pending slot
```
### Hook: quant firm  #hook/quant  #evidence/needed
*(pending: no confirmed fact yet)*
```
An honestly empty slot is correct. If a drafter finds one, it returns needs_input and writes nothing in its place.

## Logged Gaps
A claim that came up in an interview with no confirmed fact is written under Logged Gaps and nowhere else. A logged gap is not evidence: the evidence check ignores that section.
