"""Command-line workflow: validate, export, demo, run and score."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
import time

from . import __version__
from .core import ValidationError, dataset_digest, load_dataset, load_predictions, score
from .providers import Config, PROMPT_VERSION, ProviderError, generate, messages_for
from .reports import write_reports


def _write_jsonl(path: Path, rows, *, exclusive: bool = False) -> None:
    with path.open("x" if exclusive else "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def _select_groups(items: list[dict], limit: int | None) -> list[dict]:
    if limit is None:
        return items
    if limit <= 0:
        raise ValidationError("--limit-groups must be a positive integer")
    selected = set(list(dict.fromkeys(row["group_id"] for row in items))[:limit])
    return [row for row in items if row["group_id"] in selected]


def _metadata(evidence_type: str, items: list[dict]) -> dict:
    return {"evidence_type": evidence_type, "created_at": datetime.now(timezone.utc).isoformat(),
            "tool_version": __version__, "python_version": platform.python_version(),
            "dataset_sha256": dataset_digest(items), "prompt_version": PROMPT_VERSION,
            "base_scenarios": len({row["group_id"] for row in items}),
            "prompt_instances": len(items), "independent_native_review": "pending"}


def _new_output(path: str) -> Path:
    out = Path(path)
    out.mkdir(parents=True, exist_ok=False)
    return out


def _print_summary(report: dict, out: Path) -> None:
    summary = report["summary"]
    print(f"{report['run_label']}: {summary['correct']}/{summary['total']} correct; "
          f"{summary['accuracy']:.1%} end-to-end task success")
    print(f"JSON report: {out / 'report.json'}")
    print(f"HTML report: {out / 'report.html'}")


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="Auditable Uzbek AI regression checks (synthetic seed v0.1)")
    cli.add_argument("--version", action="version", version=__version__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name in ("validate", "export", "demo", "run", "score"):
        command = commands.add_parser(name)
        command.add_argument("--dataset", help="Custom JSONL dataset; defaults to bundled seed cases")
        if name in {"export", "demo", "run"}:
            command.add_argument("--limit-groups", type=int, help="Select this many full scenario groups")
        if name in {"demo", "run", "score"}:
            command.add_argument("--out", required=True, help="New output directory (never overwrite a run)")
        if name == "export":
            command.add_argument("--output", required=True, help="New model-facing JSONL file without gold labels")
        elif name == "run":
            command.add_argument("--provider", choices=("ollama", "anthropic", "openai-compatible"), required=True)
            command.add_argument("--model", required=True, help="Exact model identifier available on your server/account")
            command.add_argument("--base-url", help="API base, e.g. http://127.0.0.1:11434/v1 for compatible mode")
            command.add_argument("--api-key-env", help="Environment variable containing API key; value is never saved")
            command.add_argument("--timeout", type=float, default=60)
            command.add_argument("--max-tokens", type=int, default=512)
            command.add_argument("--temperature", type=float, help="Omit to retain provider default")
            command.add_argument("--anthropic-version", default="2026-10-21")
        elif name == "score":
            command.add_argument("--predictions", required=True, help="JSONL with id, response and optional status")
            command.add_argument("--label", default="Imported predictions (unverified provenance)")
            command.add_argument("--min-accuracy", type=float, help="Exit 1 below threshold (0..1), useful for CI")
    return cli


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        items = _select_groups(load_dataset(args.dataset), getattr(args, "limit_groups", None))
        if args.command == "validate":
            print(json.dumps({"valid": True, "prompt_instances": len(items),
                              "base_scenarios": len({row["group_id"] for row in items}),
                              "categories": dict(Counter(row["category"] for row in items)),
                              "variants": dict(Counter(row["variant"] for row in items)),
                              "dataset_sha256": dataset_digest(items)}, ensure_ascii=False, indent=2))
            return 0
        if args.command == "export":
            _write_jsonl(Path(args.output), ({"id": row["id"], "messages": messages_for(row["prompt"])}
                                           for row in items), exclusive=True)
            print(f"Exported {len(items)} model-facing prompts to {args.output}; no gold answers or rationales")
            return 0
        if args.command == "score":
            threshold = args.min_accuracy
            if threshold is not None and not 0 <= threshold <= 1:
                raise ValidationError("--min-accuracy must be between 0 and 1")
            predictions = load_predictions(args.predictions)
            report = score(items, predictions, run_label=args.label)
            report["metadata"] = _metadata("imported_unverified", items)
            out = _new_output(args.out)
            _write_jsonl(out / "dataset.jsonl", items)
            _write_jsonl(out / "predictions.jsonl", predictions.values())
            write_reports(report, out)
            _print_summary(report, out)
            return 1 if threshold is not None and report["summary"]["accuracy"] < threshold else 0
        config = None
        if args.command == "run":
            config = Config(args.provider, args.model, args.base_url, args.api_key_env,
                            args.timeout, args.max_tokens, args.temperature, args.anthropic_version)
            config.validate()  # Validate before making directories or requests.
        out = _new_output(args.out)
        metadata = _metadata("simulated_fixture" if args.command == "demo" else "model_run", items)
        if config:
            metadata.update(config.public_metadata())
        else:
            metadata["description"] = "Deterministic fabricated fixtures with deliberate failures; NO model inference."
        _write_jsonl(out / "dataset.jsonl", items)
        _write_jsonl(out / "prompts.jsonl", ({"id": row["id"], "messages": messages_for(row["prompt"])} for row in items))
        (out / "run.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        predictions = {}
        # Flush each result to preserve partial progress if the process is interrupted.
        with (out / "predictions.jsonl").open("w", encoding="utf-8") as handle:
            for index, row in enumerate(items):
                start = time.monotonic()
                record = {"id": row["id"], "status": "ok"}
                if config:
                    try:
                        record.update(generate(config, row["prompt"]))
                        if record.get("truncated"):
                            record.update(status="error", error="Provider reported a truncated completion")
                    except ProviderError as exc:
                        record.update(status="error", response="", error=str(exc))
                    record["latency_ms"] = round((time.monotonic() - start) * 1000, 2)
                    print(f"[{index + 1}/{len(items)}] {row['id']}: {record['status']}", file=sys.stderr)
                else:
                    record["response"] = json.dumps(row["expected"], ensure_ascii=False)
                    if index % 13 == 0:
                        record.update(status="error", response="", error="Simulated provider error")
                    elif index % 11 == 0:
                        record["response"] = "DEMO: deliberately invalid JSON"
                    elif index % 7 == 0:
                        record["response"] = '{"demo_wrong_answer": true}'
                predictions[row["id"]] = record
                handle.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
                handle.flush()
        label = f"{config.provider} / {config.model}" if config else "SIMULATED DEMO — NOT MODEL RESULTS"
        report = score(items, predictions, run_label=label)
        report["metadata"] = metadata
        write_reports(report, out)
        _print_summary(report, out)
        return 1 if config and report["summary"]["errors"] else 0
    except (ValidationError, ProviderError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
