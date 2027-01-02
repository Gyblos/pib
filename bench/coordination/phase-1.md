# Coordination pilot · Claude Haiku 5.5

Local pib 0.1.1-alpha, thinking off, separate one-turn CLI calls. Three runs per task and arm. Three jobs per batch. The prior fixture self-test is excluded.

| Arm | Pass | Calls | Input | Output | USD | USD/pass | Median seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 13/15 | 17 | 6908 | 4663 | 0.003022 | 0.000232 | 1.49 |
| B | 14/15 | 81 | 43356 | 12807 | 0.011346 | 0.000810 | 4.19 |
| C | 15/15 | 72 | 36994 | 11377 | 0.009777 | 0.000652 | 4.37 |
| D | 11/15 | 72 | 37855 | 12567 | 0.010508 | 0.000955 | 4.53 |
| Total | 53/60 | 242 | 125113 | 41414 | 0.034653 | 0.000654 | 4.03 |

| Task | A solo | B lead | C direct | D record |
|---|---:|---:|---:|---:|
| sequence | 2/3 | 3/3 | 3/3 | 1/3 |
| review | 3/3 | 3/3 | 3/3 | 1/3 |
| stable | 3/3 | 3/3 | 3/3 | 3/3 |
| revision | 2/3 | 2/3 | 3/3 | 3/3 |
| conflict | 3/3 | 3/3 | 3/3 | 3/3 |

## Failed attempts

- sequence-1-D — v1: AssertionError: 2
- review-1-D — v1: ValueError: duplicate or non-reproducing finding
- revision-1-A — v1: IndentationError: expected an indented block after 'if' statement on line 2
- revision-1-B — v2: ValueError: API modules must use only standard library imports
- sequence-3-A — v1: AssertionError: 6
- sequence-3-D — v1: AssertionError: 6
- review-3-D — v1: ValueError: duplicate or non-reproducing finding

## What this measures

These are real model outputs on synthetic exercises. The external controller passes selected text between roles and delivers the sources to an offline Docker grader. The model cannot run tools or inspect the hidden checks. We log metadata, usage and event order, not prompts or generated source. Elapsed time includes CLI and grading overhead under concurrent load. Input includes cache reads and writes. Costs are calculated from returned usage at [standard API rates](https://platform.claude.com/docs/en/about-claude/pricing), excluding a separate setup probe and any taxes. They are not invoice data.

- A returns a single submission per phase. B routes through main. C and D forward two proposals to the integrator on sequence and conflict. In review, all three teams isolate reviews and use main to synthesize.
- Only stable and revision exercise D's in-memory versioned record. Clients in C receive the same current packet directly. B adds a relay call. Main plans on contract tasks and synthesizes on the others. Only the lead writes the combined conflict solution. There is no concurrent git merge.
- Revision requires verified v1 before v2. The restart is a fresh context at the phase boundary. Every call starts fresh, including the other roles. This does not measure recovery from a lost native session. A read event means the controller supplied the contract, not proof of understanding.
- Work assignments and communication are fixed externally. This does not test autonomous delegation, persistent memory or native Hub scheduling. There is no equal-cost retry arm. Three repeats of five small exercises cannot establish production superiority.
