# Uzbek AI Eval

**Find reproducible failures in Uzbek AI applications.**

[O‘zbekcha qo‘llanma](README.uz.md) · [Dataset card](docs/DATASET_CARD.md) · [Methodology](docs/METHODOLOGY.md) · [Contribute](CONTRIBUTING.md)

An open, dependency-free Python regression harness for structured Uzbek tasks.
It checks whether the same task still works when written in Latin, Cyrillic,
or with different apostrophe characters. It also exercises evidence-based answers,
extraction, arithmetic, logic, instruction following, and benign document-level
prompt injection.

**Status: working alpha, seed data awaiting independent native-Uzbek review.**
The initial release contains **30 original synthetic scenarios × 3 variants = 90
prompt instances**. These are correlated checks, not 90 independent tasks. This is
a small application regression pack, not a validated measure of Uzbek fluency or
a model leaderboard. Bundled demo results are explicitly simulated.

## Why this project exists

An Uzbek chatbot can succeed on one spelling and fail on an equivalent input. A
developer needs to reproduce the failure, inspect the exact expected and observed
answer, and check that a later model or prompt change does not bring it back.
This repository provides that workflow with transparent data and scoring.

It complements established work such as [TUMLU](https://aclanthology.org/2025.acl-long.1112/)
and [UzBench](https://github.com/shahzodbeksoporboyev-articles/uzbench).
It makes no claim to be the first Uzbek evaluation or script-robustness project.

## Start in one minute — no API key

Python 3.10 or newer is required. Clone or download this repository, then:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install .
uzbek-eval validate
uzbek-eval demo --out results/demo
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1` instead.
Open `results/demo/report.html` in a browser. The demo makes **no network requests**
and uses fabricated fixtures with deliberate errors to demonstrate the report.
The program never labels those scores as a model's performance.

Without installing, on Linux/macOS use `PYTHONPATH=src python -m uzbek_ai_eval validate`.

## What is included

| Component | Purpose |
| --- | --- |
| 30 base scenarios / 90 variants | Original seed cases, with answer rationales and provenance |
| Strict JSON scoring | Reject malformed output, duplicate keys, extra fields and incorrect types |
| Per-category and per-variant reports | Locate which task or input representation fails |
| All-variants-correct metric | Count a scenario as robust only when every variant passes |
| Ollama, Claude and compatible HTTP adapters | Run local or hosted models using the same task prompts |
| Prompt export / prediction import | Integrate a different evaluation runner without exposing gold labels |
| HTML + JSON reports | Inspect every failure offline or process results in CI |
| Unit tests and GitHub Actions | Check scoring, data integrity and adapter behavior without paid inference |

No model training, proprietary data collection, user tracking, or real-model
ranking is included in this release.

## Run an actual model

### Local Ollama

Start Ollama and install a model that fits your machine. Replace `YOUR_MODEL`
with its actual identifier; the tool does not download models automatically.

```bash
uzbek-eval run --provider ollama --model YOUR_MODEL \
  --limit-groups 2 --out results/ollama-smoke
```

Omit `--limit-groups` for the complete dataset. A group contains all three input
variants, so two groups make six requests. Run directories are never overwritten.

### Claude Messages API

Set `ANTHROPIC_API_KEY` securely in your environment, then use an exact model ID
available to your API account:

```bash
uzbek-eval run --provider anthropic --model YOUR_CLAUDE_MODEL \
  --limit-groups 2 --out results/claude-smoke
```

This command makes paid API requests under your provider account. It is separate
from the offline demo. No API request was made to produce the included examples.
Do not put keys in repository files or command arguments. The default API version
is `2026-10-21`, with provider-default sampling; see [provider notes](docs/PROVIDERS.md).

### A compatible chat-completions server

The base URL must include `/v1` when the server expects it. Local Ollama also
provides this interface:

```bash
uzbek-eval run --provider openai-compatible --model YOUR_MODEL \
  --base-url http://127.0.0.1:11434/v1 \
  --limit-groups 2 --out results/compatible-smoke
```

For an authenticated HTTPS server, add `--api-key-env YOUR_KEY_ENV_VARIABLE`.
Compatibility varies by server and model; this adapter uses `max_tokens` and
plain message text, not every provider's specialized API.

## Export prompts and import predictions

```bash
uzbek-eval export --output prompts.jsonl
```

Each exported line contains only `id` and `messages`. Expected answers, rationales,
tags, and review metadata are excluded. Produce a JSONL file with one response
per ID:

```json
{"id":"your-existing-item-id","response":"{\"answer\":42}","status":"ok"}
```

The example is a format illustration; use IDs and schemas from your actual
export. Error records use `"status":"error"` and may include an `error` string.

```bash
uzbek-eval score --predictions predictions.jsonl --out results/imported
```

Duplicate and unknown IDs are rejected. Missing responses count as failures.
For a custom or subset dataset, pass the same file with `--dataset` when exporting,
running and scoring. Every run saves its `dataset.jsonl` snapshot for this purpose.

CI can enforce a target on a fixed, reviewed regression pack:

```bash
uzbek-eval score --dataset results/ollama-smoke/dataset.jsonl \
  --predictions results/ollama-smoke/predictions.jsonl \
  --out results/ci-check --min-accuracy 0.8
```

Exit codes: `0` completed; `1` score below threshold or a model run with provider
errors; `2` invalid input/configuration or file error. Incorrect model answers
alone do not make `run` exit nonzero; use `score --min-accuracy` for a quality gate.

## Interpret results carefully

- **Task success:** correct outputs divided by every dataset item, including
  missing and errored ones.
- **Coverage:** responses received, reported independently from correctness.
- **Valid JSON rate:** syntactically valid JSON values. The HTML card separately
  shows **valid JSON objects** (`valid_format_rate`); a valid object can still
  have the wrong fields, values or types.
- **Robust scenario success:** complete scenario groups whose three variants all
  pass. Three equally wrong answers never count as success.
- **Agreement:** outputs agree across variants; interpret separately from success.

String contents are exact, including case and apostrophes. Object key order and
insignificant JSON whitespace do not matter. Boolean, integer, and float types
are distinct. These constraints target structured application outputs, not
free-form translation or literary quality.

## Develop and contribute

```bash
python -m unittest discover -s tests -v
```

Useful contributions include independently reviewing Uzbek wording, adding real
failure cases with permission, auditing gold answers, and running reproducible
model experiments. See [CONTRIBUTING.md](CONTRIBUTING.md), the
[impact plan](docs/IMPACT_PLAN.md), and [limitations](docs/METHODOLOGY.md).

## Licenses and provenance

Code and documentation: [MIT](LICENSE). Original seed data:
[CC0-1.0](LICENSE-DATA). Initial implementation and seed cases were produced with
AI assistance; independent human review is pending. No examples were copied from
the related benchmarks. Maintainer account: [Bahromjon7](https://github.com/Bahromjon7).
