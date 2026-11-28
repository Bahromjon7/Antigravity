# Model adapter notes

The installed package needs only Python's standard library. HTTP adapters use
`urllib`; API credentials remain in environment variables and request headers.
No API credentials are needed for `validate`, `demo`, `export` or `score`.

## Supported request contracts

| Adapter | Base URL | Request path | Extracted answer |
| --- | --- | --- | --- |
| `ollama` | `http://127.0.0.1:11434` by default | `/api/chat` | `message.content` |
| `anthropic` | `https://api.anthropic.com/v1` by default | `/messages` | concatenated `content` blocks of type `text` |
| `openai-compatible` | explicit `--base-url`, normally ending `/v1` | `/chat/completions` | first `choices[].message.content` |

The Ollama/compatible requests set `stream: false`. Claude uses the default
non-streaming Messages request. All requests include only the system instruction
and one task prompt. No tools or retrieval plugins are enabled.

Each response preserves allowlisted model identity, stop reason, integer token
usage fields and elapsed request time. Stop reasons `length` and `max_tokens`
are marked as truncated and counted as provider errors, even if a prefix looks
like a correct answer. Unknown/empty response shapes become errors, not guesses.

## Claude API versions and sampling

The default `anthropic-version` is `2026-10-21`. According to Anthropic's
[migration guide](https://platform.claude.com/docs/en/api/migration-2026-10-21),
that version rejects `temperature`, `top_p` and `top_k`. The adapter omits them and
rejects an explicit `--temperature` before making requests.

For an older compatible experiment you can explicitly set
`--anthropic-version 2023-06-01`. That version can accept sampling controls, but
model-specific restrictions still apply. An HTTP error is recorded as such.
The version and sampling settings are saved with the run. No universal model
list is bundled; choose an exact model ID available in your API account.

Official contract: [Messages API](https://platform.claude.com/docs/en/api/messages).

## Ollama and compatible servers

Native Ollama maps `--max-tokens` to `options.num_predict` and optional
`--temperature` to `options.temperature`. Without an explicit temperature the
server's default is used. The model must already be installed and the server
running. This program does not download weights or start a server.

The compatible adapter sends `max_tokens`, messages, optional temperature, and
`stream: false`. Some servers require a different token field, support a
different message contract, or reject sampling controls. Such servers need a
small adapter contribution or prompt export/import, not a claim of universal
compatibility.

Sources: [Ollama chat](https://docs.ollama.com/api/chat) and
[Ollama compatibility](https://docs.ollama.com/api/openai-compatibility).

## Transport and credentials

Remote endpoints must use HTTPS. Plain HTTP is allowed only for literal loopback
hosts (`localhost`, `127.0.0.1`, `::1`). Base URLs cannot contain credentials,
queries or fragments. Select a trusted provider endpoint: supplying an endpoint
and an API-key environment name authorizes sending that key to that server.

Redirects are disabled so authorization headers are not forwarded to a redirect
target. Response bodies are limited to 4 MiB. Error messages retain HTTP status
codes but not remote error bodies, which could echo credentials. No automatic
retry is performed. Keys never enter public run metadata or generated reports.

The harness does not upload results anywhere. A `run` sends task prompts to the
chosen model endpoint; custom datasets may contain private material, so review
them before choosing a hosted provider. Locally saved raw model answers can
contain data from those prompts. Review a results directory before publishing it.
