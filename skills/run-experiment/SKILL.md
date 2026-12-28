---
name: run-experiment
description: Use when planning, implementing, running, reproducing or reporting research experiments.
---

# Running experiments

I must be able to run, debug and interpret any experiment
without an agent. Keep experiments simple and easy to audit.

Use the file conventions below by default, adapting them to
the project where appropriate.

## Planning

Explain in README.md what we are investigating, why it matters
and how the experiment answers our questions. Include enough
context that I don't need to remember previous work.

- For exploratory work, state what we hope to learn.
- For confirmatory work, agree on the design and decision
  criteria before seeing results. Ask me for my predictions
  and confidence.
- Note the expected winner, the margin, what is held constant, and what result would change my mind.
- Explain what varies, what stays fixed and why.
- When comparing methods, agree on fair tuning.
- When reproducing published work, check the paper and
  reference implementation and document deviations.

Preserve the original plan once results are known. Discuss,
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
- Introduce shared abstractions only as concrete needs emerge.

## Verification

Verify that the implementation matches the design. Exercise
the execution and reporting paths with a small test. Test
decision logic where applicable.

Prefer independent review, especially for new methods,
statistical analyses and consequential experiments.

## Reproducibility

Iterate freely during development. Keep development outputs
separate from reported results.

Preserve enough information to reproduce reported results,
including code, configuration, environment, seeds and inputs.
Use snapshots where helpful. Document how to rerun the experiment.

## Reporting

After one read of RESULTS.md, I should be able to state each
result in a sentence.

- Organize results by question. Show agreed criteria alongside
  observations and verdicts where applicable.
- Generate quantitative content and verdicts from saved outputs.
  Link to the underlying data.
- Prefer figures that make comparisons and uncertainty clear.
  Explain unfamiliar metrics.
- Clearly distinguish exploratory and confirmatory findings.

Keep interpretation in NOTES.md. Let me interpret the results
before sharing yours.
