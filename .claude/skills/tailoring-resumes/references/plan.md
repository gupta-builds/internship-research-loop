# Plan template and checks

## The two scripts
Run each once on the scratch file. The file holds one line per selected bullet, in the rephrased form, and a `## Skills` heading above any reordered skills line.

```
python3 .claude/skills/checking-evidence/scripts/evidence_check.py <scratch> --kind resume --facts <Main Resume.md> <project notes>
python3 .claude/skills/humanizing-writing/scripts/humanizer_check.py <scratch> --kind resume --sources <Main Resume.md>
```

- Never pass `--jd` for a resume. The posting is not a source about Anant.
- `evidence_check.py` exits 0 (clean), 1 (findings) or 2 (it did not run). The humanizer exits 0 or 1 the same way, and a warning alone exits 0. A warning is a prompt to look, not a block.
- Read `checking-evidence/references/limits.md` for how to read a finding. The script matches values, not sentences. A true fact on the wrong role and "contributed" turned into "led" are for you to read.
- Each script prints its own last line. Copy both into the report unedited.

## Template
```
## Content plan: <Role> - <Company>

Variant: <resume_variant>   Tier: <1 or 2>

### Lead bullet
<bullet cite> answers "<posting requirement>" because <one clause>.

### Order
1. <Main Resume.md heading, bullet text start>
2. <project note path, bullet text start>

### Rephrasings
| original | new | why the fact is unchanged |

### Covered posting terms
<term>: <bullet cite>

### Audit and ATS
<each screening-audit item: answer>   <each ATS item: answer>

### Gaps
- <requirement>: no evidence. asked: no.

### needs_input
- <one question for Anant per gap>
```

## Synthetic example
Invented for this file. Not Anant's facts.

```
## Content plan: Backend Intern - Example Systems Inc.

Variant: systems   Tier: 2

### Lead bullet
Experience, "Reduced latency" bullet answers "tune a service under load" because it names a measured change.

### Order
1. Experience, Reduced latency on the telemetry API
2. Projects, Built a print queue in Go

### Rephrasings
| original | new | why the fact is unchanged |
| Built a print queue in Go | Designed a queueing service in Go | same project, same tool, "service" names what it is |

### Covered posting terms
queueing: Projects, print queue. Go: Skills line.

### Audit and ATS
Personal repo called open source: no. Working link on the project: present in the bank, not opened. Tutorial-shaped project: no.

### Gaps
- Kubernetes: no evidence (the bank lists it under Logged Gaps). asked: no.

### needs_input
- Has Jordan used Kubernetes in any project? If yes, name the project.
```
