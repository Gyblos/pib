# Does telling the model about Blood's manual help?

Blood is newer than what models know. In a project written in it, pib tells the model once to read the manual before writing: `pib docs blood overview`, `language` and `traps`. This was tried to see if that note earns its place. **The rule was written before any counted run.**

## The plan

- **Arms.** `without`: `main` at 922201d. `with`: the branch of PR #38. Same model (`claude-haiku-5-5`), settings and prompt. The compiler, 0.0.28, is installed in both, so a model can also find its manual alone.
- **Work.** Ten programs to write from nothing, in a folder with only `package.blood`. Five runs of each in each arm, in pairs and in random order.
- **Judge.** A program compares the output with that of a reference in Python, on cases that the model doesn't see. Solved means that all of them are right.
- **Limits.** 3 cents and 6 minutes for each run, 1 dollar for all.
- **Rule.** The note stays if it solves more, or if it solves no fewer and costs at least 20% less for each solved program, with a 95% interval that leaves out zero. Otherwise it goes.

## The result

| | Without the note | With it |
|---|---|---|
| Solved | 29 of 31 | 30 of 31 |
| Cost for each solved program | 2.05 cents | **1.33 cents** |
| Steps, median | 21 | 16 |
| Time, median | 78 s | 65 s |

It costs **35% less** (95% interval: 22% to 45%), and the difference in what it solves can be chance. By the rule, the note stays.

**Why.** Without the note, 30 of 31 runs looked for help alone and found the skill for agents that comes with the compiler. It is good, but longer than the three pages that the note names, and finding it takes steps.

## What it doesn't say

- **The money ended at 31 pairs of the 50 planned.** Three programs for each arm is little to say something of one of them.
- These are small programs, with one small model. A larger project, or another model, can be different.
- It doesn't show that the model writes *better* Blood: both solve nearly everything.
- With the compiler installed, `pib docs blood` shows the compiler's own manual. The copy that pib carries is for when it isn't there, and this doesn't measure that.

## What went wrong

- A first start was thrown away within a minute: the copy of `with` did not run, so its runs ended at once without a request. No pair had ended.
- With that and the trials of the scripts it came to 1.10 dollars, 10 cents over the limit.
- One run of `with` listed the folder where these scripts were, and read nothing there. It is the only one of `with` that failed.

[`results/blood-manual.jsonl`](../results/blood-manual.jsonl) has every run, and `stats.py` gives these numbers from it. `judge_test.py` tries the judge without a model.
