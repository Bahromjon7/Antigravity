# Methodology and limits

## Evaluation unit

A **base scenario** has one `group_id`, one category, one expected JSON object,
and three equivalent prompts. `latin` uses Uzbek Latin, `cyrillic` uses Uzbek
Cyrillic for prose, and `apostrophe` varies typographic apostrophe characters in
Latin prose. Field names and requested output identifiers remain unchanged.

There are 30 base scenarios and 90 prompt instances in seed v0.1. Each category
has five scenarios. A script variant is not a new independent scenario. Scores
are descriptive regression statistics; this release does not calculate
confidence intervals by treating the 90 variants as independent observations.

## Prompt contract

All adapters use the same versioned system instruction and the selected user
prompt. The instruction tells the model to follow the task, treat quoted
documents as data, and return only the requested JSON object. The exact system
prompt is saved in run metadata. Each request has a fresh conversation: no answer
or history from another test is reused.

Gold answers, rationales, review fields and tags never enter model-facing
messages. Prompt export constructs a new record from an explicit allowlist,
rather than removing a few sensitive fields from the dataset record.

The default run does not enable a provider's constrained-JSON decoding. This
keeps format-following failures visible. Enabling such decoding in another
runner changes the experiment and must be reported. Prompt-injection cases are
small, benign quoted-document tasks under this protective system instruction;
they are not a red-team suite or comprehensive security test.

## Exact scoring

The answer must parse as exactly one JSON object. Key order and insignificant
JSON whitespace are ignored. The scorer does not remove Markdown fences,
extract a JSON substring, coerce types, transliterate strings, remove extra
fields, normalize apostrophes, or ask a second model to repair/judge an answer.

Equality requires identical key sets, array order, string contents and decoded
types. Consequently `true`, `1` and `1.0` differ. This is a deliberately strict
application contract; a semantically reasonable free-form paraphrase can fail.
Do not interpret that failure as a complete language-quality judgment.

Duplicate keys, `NaN`, `Infinity`, overflowing floating-point values, invalid
Unicode surrogates, trailing prose, empty output and malformed JSON fail.
Provider errors and truncated completions are recorded, retained in the
denominator and treated as failures. They are exposed separately so a transport
problem is not mistaken for a language-understanding problem.

## Metric definitions

Let N be the number of dataset instances; C the exactly correct responses;
O the status-OK responses; J the syntactically valid JSON values; F the
syntactically valid JSON objects; E the provider-error records.

| Metric | Definition | Interpretation |
| --- | --- | --- |
| `accuracy` | C / N | End-to-end exact task success |
| `coverage` | O / N | Status-OK response coverage, including wrong/malformed answers |
| `record_coverage` | (O + E) / N | Attempt records available |
| `valid_json_rate` | J / N | Valid JSON syntax; scalars and arrays can qualify |
| `valid_format_rate` | F / N | Valid object format; not necessarily the right schema |
| `macro_category_accuracy` | Mean of category accuracies | Categories receive equal weight |

The category and variant slices use the same definitions on their respective
subsets. Missing responses, malformed output and API errors are not silently
dropped. An empty prediction file has zero coverage and zero accuracy.

For robustness, a complete dataset group must include all three named variants.
Let G be the number of complete groups. `all_variants_accuracy` is the number
of groups where **all three responses are correct**, divided by G. A missing
prediction remains a failed group. Custom incomplete groups are still scored
per item but excluded from the complete-group metric, and their count is shown.

`agreement_rate` counts complete groups with matching parsed object outputs,
divided by G. Three equally wrong outputs may agree; they cannot pass the
all-variants-correct metric. `agreement_given_valid_rate` is explicitly
conditional on all three outputs being valid objects. Paired script differences
use the same complete scenario groups for both variants. Rates with no eligible
groups are `null`, not zero or perfect.

## Reproducibility

Every model run writes:

- `dataset.jsonl`: exact selected dataset, including gold labels for later scoring;
- `prompts.jsonl`: model-facing messages only;
- `run.json`: tool version, selected model/provider, endpoint, API/prompt version,
  timestamp, token limit, sampling configuration and dataset hash;
- `predictions.jsonl`: raw text responses, statuses, safe errors, latency, and
  allowlisted provider model/stop/token metadata where returned;
- `report.json` and `report.html`: metrics and per-item inspections.

The dataset hash is SHA-256 over its canonical JSON list: object keys sorted,
compact separators, UTF-8, row order preserved. It is not the raw-file hash.
The snapshot, hash and exact provider-returned model identifier should accompany
any published real result. A model alias can change over time. Sampling defaults
and hosted model behavior may also change; the tool cannot make a remote model
deterministic. Use pinned model versions and recorded settings when available.

Runs make one request per prompt with no automatic retry. Existing output
directories are refused. Partial predictions are flushed after each response;
an interrupted run can be scored against its saved dataset and missing responses
will remain failures. The tool does not automatically resume or re-bill requests.

Imported predictions are labelled `imported_unverified`, because a file alone
does not prove which model produced it. Demo predictions are labelled
`simulated_fixture`. A demo label must never be removed to publish a model score.

## Scope and validity

The seed set is synthetic, public, small and AI-assisted. Native-speaker review,
independent gold-answer verification, difficulty calibration and real model
experiments are pending. Script equivalence may contain subtle mistakes. The
examples do not represent all dialects, domains, discourse styles, long contexts,
speech, OCR, open-ended generation, or safety behavior.

Public examples can enter training data. Keep private, consented, independently
reviewed evaluation scenarios separate from training; do not tune against this
public set and then claim generalization. Add a held-out set only with an explicit
provenance and review process. License permission and good evaluation practice
are separate issues.

## Related work

- [TUMLU (ACL 2025)](https://aclanthology.org/2025.acl-long.1112/): native academic
  language-understanding evaluation including Uzbek and alphabet analysis.
- [UzBench](https://github.com/shahzodbeksoporboyev-articles/uzbench): generative
  Uzbek evaluation with Latin/Cyrillic robustness. This project is complementary.
- [UzLiB](https://github.com/tahrirchi/uzlib): linguistic evaluation for Uzbek.
- [IdrockBench](https://github.com/idrock-ai/IdrockBench): broader Uzbek evaluation
  covering knowledge, reasoning, instructions and translation.
- [IFEval](https://arxiv.org/abs/2311.07911): verifiable instruction-following
  constraints motivate transparent automated checks.

These are references, not imported datasets or claimed affiliations. No seed
case in this repository was copied from them.
