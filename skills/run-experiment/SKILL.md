---
name: run-experiment
description: Use when planning, configuring, launching, resuming or summarizing a research experiment, reproducing published work, or writing an experiment's README, TOML config, launcher, figures or tables.
---

# Running experiments

**I must be able to run, debug and interpret any experiment without the agent.** If this repository
already has an experiment runner, use it and apply these rules through it rather than writing a
second launcher.

Use this only when the result will be evidence for a claim. A quick check is a probe (`probe` skill).

## Question gate

Before any code, the README opens with this block. I write the prediction; never fill it in for me.
If I haven't written it, ask. If both outcomes lead to the same next step, say so and stop.

```
Serves: <open question or claim in RESEARCH.md>
I predict: <one line, rough confidence>
If yes → <next step>. If no → <next step>.
```

## Before the run

- Write the plan and README first: the question, what is fixed and what is varied, the commands,
  the expected runtime and the success criteria.
- List the planned figures and tables: what each shows, its axes or rows and columns, and the
  question it answers. This is the minimum; more can be added after the run.
- When reproducing published work, compare against both the paper and the authors' code, and list
  every difference in the README. Don't add choices neither makes without a stated reason.
- When methods are compared, ask me how to tune them fairly.
- Confirm the exact launch command with me before starting a long run.

## The config file

- One TOML file per experiment, next to its launcher, holds every setting. Change settings there,
  not in code. Group it into tables by purpose, e.g. `[inputs]`, `[data]`, `[run]`, `[criteria]`,
  and the published values being compared against.
- If the repository's runner fixes the config format, keep its format and put the remaining settings
  and success criteria at the top of the script instead.
- A short comment on each value says where it comes from: the paper (page or figure), the authors'
  code, or our own choice with the reason.
- Pin every input file by path and sha256; a `check` stage verifies them before anything runs.
- Success criteria live in the file as numbers, written before any run.
- Code reads only the keys the file defines and fails on missing or unknown keys. No defaults
  hidden in code.
- The launcher expands the file into a `plan.csv` with one row per run and its exact command.
  Compare the plan against the recorded snapshot on resume. If it differs, stop and say to use a
  fresh stage directory.

## The launcher

- One readable launcher per experiment, with named stages. Finished runs are skipped, so a rerun
  resumes. Devices can be added or removed while a stage runs.
- For new tta-mammo Python launchers, call `launch.freeze(..., stage_root=root)` before loading the
  protocol or expanding a persisted plan. Keep the stage root under the main repo's
  `experiments/<name>/out/`. Resume from its `snapshot.json` and keep the referenced snapshot worktree.
- Each run directory records its settings, code version, input hashes and hardware.
- Error messages say what went wrong and what to do next.
- The launcher builds the planned figures and tables from the run directories; rerunning the
  summarize stage rebuilds them.
- If the project uses an experiment tracker, the launcher syncs results to it without being asked:
  in the background as runs finish and once more when a stage ends; one tracker run per run
  directory plus a summary run per stage with the figures and tables. A failed sync keeps results
  on disk, prints the command that redoes it, and makes the stage exit non-zero.

## Results on disk

- The results directory on disk is the only source of truth. The tracker mirrors it; nothing reads
  results back from the tracker.
- The README explains every output column and how to view the results.
- Link only the current output version. Older `_vN` folders stay on disk, unmentioned.
- Keep final model weights, if any. Resume state from finished runs can be deleted.

## README.md, RESULTS.md and NOTES.md

I form my own interpretation before seeing yours. Three files per experiment, with no separate
CLAUDE.md or interp/ folder:

- `README.md`: the plan only: question, design, criteria, predictions. No results, no interpretation,
  not even an outcome line. Predictions and hypotheses are never reworded after the run.
- `RESULTS.md`: facts only (below).
- `NOTES.md`: interpretation. First section `## User`, mine; leave a one-line placeholder when the file
  is new and never edit my text. Below it `## Claude`, yours, including the drafted RESEARCH.md edit.

`RESULTS.md` is where I look at results; I should never need to open the output files. Reader: me
coming back cold, or my advisor. It must make sense without the plan open.

Order:

1. Verdict block, exactly:
   ```
   Pre-set test: met / not met (the criterion in words, with the numbers)
   Prediction: held / failed, one line per prediction
   ```
2. One line per pre-set criterion: met or not met, with the numbers.
3. One section per question. Each has at most one figure and one small table (no more than about
   5 columns). Embed each figure (`![](<outputs>/...)`) with a plain caption: `Read:` (axes,
   encodings) and the plotted quantity. No takeaway line.
4. Side findings, if any, as numbers, one sentence each.
5. Links: README, NOTES, code, config, and the full CSV tables.

Rules:

- Facts only. No why, mechanism, reading of the outcome, or recommendation; those go in NOTES.md.
- About 60 lines. Full tables go in CSVs and are linked, not pasted.
- No internal codes (C1, J, gate, cell, arm ids) unless defined in words where first used.
- Sentences under about 30 words. Round to the precision that matters (3 decimals for AUROC).
- Status words: pass, fail, partial, not run. No emojis, bold or italics.
- Every number in RESULTS.md must be in an output file.

If the result fills an evidence slot in the outline, link it there once I have confirmed the
interpretation.

## Writing

Keep READMEs short: the answer first, then only what I need to check it.
