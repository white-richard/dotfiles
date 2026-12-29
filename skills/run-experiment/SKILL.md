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

- State what decision or understanding the experiment should
  inform and what evidence would change it.
- Check existing results and available data before proposing
  new runs.
- Identify the smallest credible experiment that could answer
  the question. Explain what additional comparisons would
  establish and what remains unresolved without them.
- Estimate the cost of expensive experiments before launching.
  Where appropriate, agree on conditions for expanding,
  stopping or revising the experiment in advance.
- For exploratory work, state what we hope to learn.
- For confirmatory work, agree on the design and decision
  criteria before seeing results. Ask me for my predictions
  and confidence.
- Where applicable, record the predicted outcome, expected
  effect size and what would change my mind.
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

Use independent evidence to verify important claims. Prefer
reference implementations, known examples, invariants and
reproducible checks where available.

Seek independent review for consequential design decisions,
new methods and statistical analyses. Give reviewers specific
claims or risks to investigate. Reuse previous reviews when
the relevant assumptions and implementation are unchanged.

## Execution

- Validate the execution and reporting paths before scaling up.
- Make long-running experiments observable and resumable.
  Record progress, failures and results in durable files.
- Automate routine monitoring outside the model. Notify the
  agent when work completes, fails, stalls, encounters resource
  risks or requires a decision.
- Verify that monitoring and failure reporting work. If
  reliable monitoring is unavailable, explain the limitation.
- Resume from verified completed work where the experimental
  design permits it.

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
- Explain unfamiliar metrics where they first appear. Include
  the unit of analysis, denominator, direction and a worked
  example where helpful.
- Clearly distinguish exploratory and confirmatory findings.

Keep interpretation in NOTES.md. Let me interpret the results
before sharing yours.
