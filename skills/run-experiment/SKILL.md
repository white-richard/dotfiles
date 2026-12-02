---
name: run-experiment
description: Use when planning, configuring, launching, resuming or summarizing a research experiment, reproducing published work, or writing an experiment's README, config, launcher, report or figures.
---

# Running experiments

Goal: I must be able to run, debug and interpret any experiment without the agent. After one read of RESULTS.md, I can state each result in a sentence, and every result number on the page was written by code, not by an agent. When unsure, choose the simpler option.
A quick look that is not evidence for a claim is a probe (`probe` skill).
If the repository already has a runner or tracker, use it rather than building a second one.

## 1. Plan: README.md

Write the plan in the README first.
Each question gets its own block, numbered Q1, Q2, ... The README opens with them. I write the predictions; if one is empty, ask.

```
Question: <one plain question with a yes/no answer>
Serves: <item in RESEARCH.md>
I predict: <mine, with rough confidence>
Pass if: <the criteria in words, one line each, with their thresholds>
If yes → <next step>. If no → <next step>.
Shows: <the figure that answers it: x, y, and what "yes" looks like>
```

Then Design: what is fixed and what varies, at most 10 plain lines.
Settings live in `config.toml`, each with a comment on where it comes from (paper, authors' code, or our reason).
When reproducing published work, compare against both the paper and the authors' code, and list every difference in the README. Don't add choices neither makes without a stated reason.
When methods are compared, ask me how to tune them fairly.
Never reword the README after results; later additions are dated and labelled post hoc.

## 2. Code: run.py and report.py

- `run.py` runs top to bottom from `config.toml`, fails on missing or unknown keys, and writes one
  directory per run under `out/` with its config, git commit, input hashes and a metrics CSV.
  Finished runs are skipped, so rerunning resumes.
- `report.py` reads only `out/` and writes `RESULTS.md` and the figures. Every number and every
  pass/fail word on the page is printed by code. No agent types a number into a markdown file.
  Rerunning `report.py` is the only way the page changes.
- A test runs `report.py` on a tiny fixture and checks the pass/fail logic.
- If the repo has MLflow, log each run's params, metrics and figure there so I can compare runs
  in the UI. Disk stays the source of truth; MLflow is a view that can be rebuilt. Link to
  MLFlow's URL where applicable.

## 3. Review and launch

- Smoke run, then an independent review (another agent, preferably another provider) of `run.py`,
  `report.py` and the smoke page. It reviews code and outputs, not prose. Fix findings first.
- Confirm the exact launch command with me before a long run.

## 4. RESULTS.md, generated

1. Per question, one line per criterion: `Q1 <criterion>. Observed <value>. Result: pass / fail.`
2. A short definition of any metric other than AUROC, sensitivity and FPR: what it is and what
   large, small, 0 or 1 mean.
3. One section per question: the question, a `Read:` line (axes and markers only), the figure,
   then a link to its CSV. Prefer figures to tables; use a table only for what a figure can't show.
   For comparisons across runs, a dot plot works well: methods as rows, one dot per draw, filled
   when the interval excludes zero, and a line at no effect.
4. Secondary readouts under their own heading, also generated, figures first as in 3.
5. Links to README, NOTES, config and the CSVs.

No interpretation, no mechanism, no recommendation.

## 5. NOTES.md

`## User` first. I write it after reading RESULTS.md and before reading yours.
Then `## Agent`: your reading and what failed and why. Never edit or draft edits to RESEARCH.md; only I change it.

Writing: short sentences, plain words, status words (pass, fail, partial, not run), no emojis,
bold or italics.
