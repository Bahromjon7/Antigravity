# Practical impact plan

This document separates the implemented alpha from work that needs human
collaboration and actual use. Milestones below are goals, not completed claims.

## Implemented in v0.1

- Original synthetic seed: 30 base scenarios / 90 script-and-orthography instances.
- Deterministic, strict typed JSON scoring with honest denominators.
- Offline demonstration, prompt export, prediction import, and provider adapters.
- Per-item HTML/JSON reports, dataset hash, and run metadata.
- Tests, dataset documentation and contribution workflow.

No user count, adoption count, model leaderboard, native-speaker validation,
grant qualification or external contribution history is claimed.

## Milestone 1 — review the seed

Ask native Uzbek speakers with relevant language or software experience to
independently review wording, script equivalence, answer uniqueness and gold
answers. Track each reviewed group and disagreements. Correct issues before
changing review status. Preserve earlier dataset versions and hashes.

**Evidence of completion:** review records for every base scenario, resolved
ambiguities, and a new versioned dataset card. A larger row count is not a
substitute for review.

## Milestone 2 — real baseline runs

Run several actually available local/hosted models with a fixed prompt contract.
Publish a reproducible run bundle per model, including failures and exact
settings. Explain model access and compute cost. Repeat surprising results and
investigate error examples before drawing conclusions.

**Evidence of completion:** real prediction files, provenance, dataset hash,
and a report another person can regenerate. No synthetic example is a baseline.

## Milestone 3 — real application regressions

Work with Uzbek chatbot or retrieval-application developers who can provide
consented, anonymized failures. Add cases that expose a distinct issue: negation,
quoted-document instruction conflict, unknown information, numeric formatting,
cross-script retrieval, or exact schema requirements. Keep a held-out review set
separate from examples used for prompt/model tuning.

**Evidence of completion:** documented bugs caught or prevented in a real
application, with permission to describe them. Record limitations and false
alarms as well as successes.

## Milestone 4 — integration and maintenance

Contribute a task adapter to an established evaluation framework if its
maintainers find the reviewed pack useful. Maintain a stable dataset schema,
versioned scoring policy and deprecation notes. Address genuine external issues
and pull requests with review, not superficial activity.

**Evidence of completion:** a working integration used by someone outside this
repository, reproducible checks in their workflow, and maintained documentation.

## How to describe the contribution honestly

Current description: “An open-source Python regression harness for structured
Uzbek tasks, with a transparent AI-assisted synthetic seed set and review pending.”

After validated use, describe what actually changed: which failure was detected,
which application adopted the check, which reviewed dataset version was used,
and whether the fix held on independent cases. Avoid claims about general AI
progress that cannot be supported by the evidence.
