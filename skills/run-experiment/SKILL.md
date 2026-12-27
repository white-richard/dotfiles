---
name: run-experiment
description: Use when planning, implementing, running, reproducing or reporting research experiments.
---

# Running experiments

I must be able to run, debug and interpret any experiment
without an agent. Keep experiments simple and easy to audit.

## Planning

Agree on the design with me before seeing results. Record
the plan in README.md.

For each research question, establish:

- Why it matters and any necessary context.
- My prediction and confidence. Ask me for these.
- What evidence would answer it.
- How the answer would inform our next step.

Explain what varies, what stays fixed and why. When comparing
methods, agree on fair tuning. When reproducing published work,
check the paper and reference implementation and document
deviations.

Preserve the agreed plan once results are known. Discuss,
date and label subsequent changes as post hoc.

## Implementation

Prefer declarative experiments. I should be able to understand
what will run and how success is judged by reading config.toml.

- Keep experimental choices, including decision thresholds,
  in TOML. Explain non-obvious choices and their sources.
- Reuse shared project code for execution, scoring and reporting.
  Keep only experiment-specific code local.
- Avoid copying code between experiments or importing from
  one experiment into another.
- Test the logic that determines each verdict.

## Verification

Verify that the implementation matches the agreed design.
Exercise the real execution and reporting paths with a small
test that avoids revealing the answers to our questions.

Prefer independent review, especially for new methods,
statistical analyses and consequential experiments. Focus
review on what changed.

## Development and final runs

Iterate freely during development. Keep development outputs
separate from final results.

Only final runs contribute to reported results. Preserve
everything needed to reproduce them, including code,
configuration, environment, seeds and input identities.
Resume from the original snapshot.

Document how to reproduce the experiment. Small numerical
differences are acceptable if the conclusions hold.

## Reporting

After one read of RESULTS.md, I should be able to state each
result in a sentence.

- Organize results by question. Show the agreed criteria,
  observations and verdicts together.
- Generate all quantitative content and verdicts from saved
  outputs. Link to the underlying data.
- Prefer figures that make comparisons and uncertainty clear.
  Explain unfamiliar metrics.
- Separate planned results from exploratory findings.

Keep interpretation in NOTES.md. Let me interpret the results
before sharing yours.
