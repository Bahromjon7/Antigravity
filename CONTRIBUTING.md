# Contributing

The most valuable early work is independent Uzbek review and reproducible real
failure cases. Please keep changes focused and explain the behavior they improve.

## Work locally

Use Python 3.10 or newer:

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
uzbek-eval validate
uzbek-eval demo --out results/contribution-demo
```

Tests must run without API keys, external network calls, or paid model inference.
Use a new output directory for every demo/run.

## Review a scenario

1. Pick one `group_id` in `src/uzbek_ai_eval/data/seed-v0.1.jsonl`.
2. Check the Latin and Cyrillic prose independently, including negation, units,
   names and output instructions. Verify that apostrophe variation preserves meaning.
3. Derive the expected answer yourself before reading the existing rationale.
4. Check that exactly one object follows the stated format and that no outside
   knowledge or unstated assumption is required.
5. Submit corrections with a plain explanation. State your review scope and
   whether you used AI assistance. Do not mark a case human-reviewed unless an
   identified human actually completed that review.

The initial seed remains `unreviewed` until this process produces evidence.
AI review alone is not independent native-speaker certification.

## Add a scenario

Each UTF-8 JSONL record requires:

| Field | Meaning |
| --- | --- |
| `id` | Unique ASCII identifier, e.g. `grounded_qa-06-latin` |
| `group_id` | Shared base-scenario identifier |
| `category` | Task category identifier |
| `variant` | `latin`, `cyrillic`, or `apostrophe` |
| `prompt` | Full task and unambiguous JSON-only output contract |
| `expected` | Exact JSON object expected as the answer |
| `rationale` | Explanation showing how the answer follows |
| `provenance` | `source`, `review_status`, and `license` strings |
| `tags` | List of descriptive strings |

IDs/categories use letters, numbers, dots, underscores or hyphens (1–128
characters, starting with a letter/number). Variant groups must share the same
category and strict typed expected object. Add all three variants to the seed.
Partial groups can be useful in custom packs but do not enter complete-group
robustness metrics.

Use original or explicitly licensed material. Remove personal information.
Do not copy exam questions, benchmark examples or private chats merely because
they can be found online. Explain provenance and permission. Seed contributions
must be compatible with CC0-1.0; code/documentation contributions use MIT.

Prefer a real, independently reproducible failure over many tiny paraphrases of
an existing case. Dataset growth should increase independent coverage, not only
the headline count. Update the dataset card when coverage or review changes.

## Publish real model results

Include the dataset snapshot/hash, exact model name, date, prompt version,
provider/API version, decoding settings, error counts and raw predictions when
you have permission to share them. Distinguish live model results from fixtures.
Do not use a simulated report, omit failed requests or edit answers by hand to
make a model's result look better.

Public scores describe this pack only. Before claiming a general improvement,
use independent reviewed held-out cases and account for correlated variants.

## Code review

Add a meaningful regression test when changing parsing, scoring, data validation
or provider behavior. Keep dependency-free operation and prompt/gold separation.
Never add API keys, generated caches, private datasets or local result folders.
Be respectful when reviewing language choices; document ambiguity and seek
native-speaker review rather than asserting certainty.
