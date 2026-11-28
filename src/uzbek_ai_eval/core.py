"""Validated datasets and deterministic scoring for small Uzbek regression packs.

The scorer deliberately does not ask another model to judge answers. Responses
must be JSON objects. Object-key order and insignificant JSON whitespace do not
matter; strings, array order, key sets, and Python-decoded JSON value types do.
In particular, ``true``, ``1`` and ``1.0`` are distinct under this contract.
"""

from __future__ import annotations

import hashlib
from importlib import resources
import json
import math
from pathlib import Path
import re
from typing import Any


VARIANTS = ("latin", "cyrillic", "apostrophe")
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")


class ValidationError(ValueError):
    """A dataset, prediction file, or response violates its data contract."""


def _object_without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> Any:
    raise ValidationError(f"Non-finite JSON number is not permitted: {value}")


def _finite_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValidationError("JSON number exceeds the finite float range")
    return parsed


def strict_json_loads(text: str) -> Any:
    """Parse exactly one JSON value, rejecting duplicate keys and non-finites.

    Markdown fences, comments, trailing prose, and Python literal syntax are not
    repaired. A valid JSON value may still fail the task's object/type contract.
    """
    if not isinstance(text, str):
        raise ValidationError("JSON input must be a string")
    try:
        result = json.loads(
            text,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_constant,
            parse_float=_finite_float,
        )
        _validate_json_value(result, "JSON value")
        return result
    except ValidationError:
        raise
    except (ValueError, TypeError, RecursionError) as exc:
        raise ValidationError(f"Invalid JSON: {exc}") from exc


def _valid_text(value: Any, label: str, *, nonempty: bool = True) -> str:
    if not isinstance(value, str) or (nonempty and not value.strip()):
        raise ValidationError(f"{label} must be a nonempty string" if nonempty
                              else f"{label} must be a string")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValidationError(f"{label} contains an unpaired Unicode surrogate") from exc
    return value


def _identifier(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValidationError(
            f"{label} must be 1–128 ASCII letters, digits, dots, underscores or "
            "hyphens, starting with a letter or digit"
        )
    return value


def _validate_json_value(value: Any, label: str) -> None:
    """Reject Python-only values, invalid Unicode and non-finite JSON trees."""
    if value is None or type(value) in (bool, int):
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise ValidationError(f"{label} contains a non-finite number")
        return
    if type(value) is str:
        _valid_text(value, label, nonempty=False)
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _validate_json_value(item, f"{label}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            _valid_text(key, f"{label} key", nonempty=False)
            _validate_json_value(item, f"{label}.{key}")
        return
    raise ValidationError(f"{label} contains a non-JSON value: {type(value).__name__}")


def _strict_equal(left: Any, right: Any) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        return left.keys() == right.keys() and all(
            _strict_equal(left[key], right[key]) for key in left
        )
    if type(left) is list:
        return len(left) == len(right) and all(
            _strict_equal(a, b) for a, b in zip(left, right)
        )
    return left == right


def validate_dataset(items: list[dict[str, Any]]) -> None:
    """Validate rows and cross-row invariants; partial variant groups are valid.

    Provenance values are recorded rather than independently verified. Custom
    packs may use their own provenance/license strings and category identifiers.
    """
    if type(items) is not list or not items:
        raise ValidationError("Dataset must be a nonempty list of records")
    seen_ids: set[str] = set()
    groups: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(items):
        label = f"Dataset row {index + 1}"
        if type(item) is not dict:
            raise ValidationError(f"{label} must be an object")
        try:
            _validate_json_value(item, label)
        except RecursionError as exc:
            raise ValidationError(f"{label} is nested too deeply") from exc
        item_id = _identifier(item.get("id"), f"{label}.id")
        group_id = _identifier(item.get("group_id"), f"{label}.group_id")
        category = _identifier(item.get("category"), f"{label}.category")
        variant = item.get("variant")
        if variant not in VARIANTS:
            raise ValidationError(f"{label}.variant must be one of {', '.join(VARIANTS)}")
        if item_id in seen_ids:
            raise ValidationError(f"Duplicate dataset id: {item_id}")
        seen_ids.add(item_id)
        _valid_text(item.get("prompt"), f"{label}.prompt")
        _valid_text(item.get("rationale"), f"{label}.rationale")
        if type(item.get("expected")) is not dict:
            raise ValidationError(f"{label}.expected must be a JSON object")
        provenance = item.get("provenance")
        if type(provenance) is not dict:
            raise ValidationError(f"{label}.provenance must be an object")
        for field in ("source", "review_status", "license"):
            _valid_text(provenance.get(field), f"{label}.provenance.{field}")
        tags = item.get("tags")
        if type(tags) is not list or any(not isinstance(t, str) or not t.strip() for t in tags):
            raise ValidationError(f"{label}.tags must be a list of nonempty strings")
        if group_id not in groups:
            groups[group_id] = {"category": category, "expected": item["expected"], "variants": set()}
        group = groups[group_id]
        if group["category"] != category:
            raise ValidationError(f"Group {group_id} has inconsistent categories")
        if not _strict_equal(group["expected"], item["expected"]):
            raise ValidationError(f"Group {group_id} has inconsistent expected answers")
        if variant in group["variants"]:
            raise ValidationError(f"Group {group_id} repeats variant {variant}")
        group["variants"].add(variant)


def _read_jsonl(text: str, label: str) -> list[dict[str, Any]]:
    rows = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = strict_json_loads(line)
        except ValidationError as exc:
            raise ValidationError(f"{label}, line {line_number}: {exc}") from exc
        if type(row) is not dict:
            raise ValidationError(f"{label}, line {line_number}: row must be an object")
        rows.append(row)
    return rows


def load_dataset(path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load a UTF-8 JSONL pack, or the packaged seed when ``path`` is omitted."""
    label = str(path) if path is not None else "bundled seed-v0.1.jsonl"
    try:
        if path is None:
            text = resources.files("uzbek_ai_eval").joinpath("data").joinpath("seed-v0.1.jsonl").read_text(encoding="utf-8")
        else:
            text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValidationError(f"Cannot read dataset {label}: {exc}") from exc
    rows = _read_jsonl(text, label)
    validate_dataset(rows)
    return rows


def dataset_digest(items: list[dict[str, Any]]) -> str:
    """Hash canonical dataset contents (row order matters; object-key order does not)."""
    validate_dataset(items)
    canonical = json.dumps(items, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _prediction_record(item_id: str, record: Any) -> dict[str, Any]:
    _identifier(item_id, "Prediction id")
    if type(record) is not dict:
        raise ValidationError(f"Prediction {item_id} must be an object")
    if "id" in record and record["id"] != item_id:
        raise ValidationError(f"Prediction map key {item_id} disagrees with its record id")
    status = record.get("status", "ok")
    if status not in ("ok", "error"):
        raise ValidationError(f"Prediction {item_id}.status must be 'ok' or 'error'")
    if status == "ok":
        _valid_text(record.get("response"), f"Prediction {item_id}.response", nonempty=False)
    elif "response" in record and record["response"] is not None:
        _valid_text(record["response"], f"Prediction {item_id}.response", nonempty=False)
    if "error" in record and record["error"] is not None:
        _valid_text(record["error"], f"Prediction {item_id}.error", nonempty=False)
    if "latency_ms" in record and record["latency_ms"] is not None:
        latency = record["latency_ms"]
        if type(latency) not in (int, float) or latency < 0 or (type(latency) is float and not math.isfinite(latency)):
            raise ValidationError(f"Prediction {item_id}.latency_ms must be finite and nonnegative")
    return {**record, "id": item_id, "status": status}


def load_predictions(path: str | Path) -> dict[str, dict[str, Any]]:
    """Load prediction JSONL. An empty file is allowed and scores as all missing."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValidationError(f"Cannot read predictions {path}: {exc}") from exc
    rows = _read_jsonl(text, str(path))
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        item_id = _identifier(row.get("id"), "Prediction id")
        if item_id in result:
            raise ValidationError(f"Duplicate prediction id: {item_id}")
        result[item_id] = _prediction_record(item_id, row)
    return result


def _counts(rows: list[dict[str, Any]]) -> dict[str, int | float]:
    total = len(rows)
    answered = sum(row["status"] == "ok" for row in rows)
    missing = sum(row["status"] == "missing" for row in rows)
    errors = sum(row["status"] == "error" for row in rows)
    correct = sum(row["correct"] for row in rows)
    valid_json = sum(row["valid_json"] for row in rows)
    valid_format = sum(row["valid_format"] for row in rows)
    return {
        "total": total, "answered": answered, "missing": missing, "errors": errors,
        "attempted": total - missing, "valid_json": valid_json,
        "valid_format": valid_format, "correct": correct,
        "accuracy": correct / total if total else 0.0,
        "coverage": answered / total if total else 0.0,
        "record_coverage": (total - missing) / total if total else 0.0,
        "valid_json_rate": valid_json / total if total else 0.0,
        "valid_format_rate": valid_format / total if total else 0.0,
    }


def score(
    dataset: list[dict[str, Any]],
    predictions: dict[str, dict[str, Any]],
    *,
    run_label: str = "Imported predictions",
) -> dict[str, Any]:
    """Score every dataset item; missing, malformed and errored outputs fail.

    ``coverage`` counts status=ok responses, including malformed responses, over
    the full pack. ``record_coverage`` also counts provider-error records. Rates
    use 0..1. All-variant rates use complete *dataset* groups, regardless of how
    many responses were supplied. They are null when no complete group exists.
    """
    validate_dataset(dataset)
    _valid_text(run_label, "run_label")
    if type(predictions) is not dict:
        raise ValidationError("Predictions must be a dictionary keyed by item id")
    validated = {key: _prediction_record(key, value) for key, value in predictions.items()}
    known_ids = {item["id"] for item in dataset}
    unknown = set(validated) - known_ids
    if unknown:
        raise ValidationError("Unknown prediction ids: " + ", ".join(sorted(unknown)))

    per_item: list[dict[str, Any]] = []
    for item in dataset:
        prediction = validated.get(item["id"])
        row = {
            "id": item["id"], "group_id": item["group_id"],
            "category": item["category"], "variant": item["variant"],
            "status": "missing", "correct": False,
            "valid_json": False, "valid_format": False,
            "reason": "missing_prediction", "expected": item["expected"],
            "parsed": None, "response": None, "error": None,
            "latency_ms": None,
        }
        if prediction is not None:
            row.update(status=prediction["status"], response=prediction.get("response"),
                       error=prediction.get("error"), latency_ms=prediction.get("latency_ms"))
            if prediction["status"] == "error":
                row["reason"] = "provider_error"
            else:
                try:
                    parsed = strict_json_loads(prediction["response"])
                    row.update(parsed=parsed, valid_json=True, valid_format=type(parsed) is dict)
                    if not row["valid_format"]:
                        row["reason"] = "expected_json_object"
                    else:
                        row["correct"] = _strict_equal(parsed, item["expected"])
                        row["reason"] = "correct" if row["correct"] else "value_mismatch"
                except ValidationError as exc:
                    row["reason"] = "invalid_json"
                    row["error"] = str(exc)
        per_item.append(row)

    by_category = {
        category: _counts([row for row in per_item if row["category"] == category])
        for category in sorted({item["category"] for item in dataset})
    }
    by_variant = {
        variant: _counts([row for row in per_item if row["variant"] == variant])
        for variant in VARIANTS if any(row["variant"] == variant for row in per_item)
    }
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in per_item:
        grouped.setdefault(row["group_id"], []).append(row)
    complete = [rows for rows in grouped.values() if {r["variant"] for r in rows} == set(VARIANTS)]
    denominator = len(complete)
    all_correct = sum(all(row["correct"] for row in rows) for rows in complete)
    comparable = [rows for rows in complete if all(row["valid_format"] for row in rows)]
    agreements = sum(all(_strict_equal(rows[0]["parsed"], row["parsed"]) for row in rows[1:]) for rows in comparable)
    paired_accuracy = {
        variant: (sum(next(row for row in rows if row["variant"] == variant)["correct"] for rows in complete) / denominator
                  if denominator else None)
        for variant in VARIANTS
    }
    robustness = {
        "total_groups": len(grouped), "complete_groups": denominator,
        "incomplete_groups": len(grouped) - denominator,
        "eligible_groups": denominator,
        "all_variants_correct": all_correct,
        "all_variants_accuracy": all_correct / denominator if denominator else None,
        "comparable_groups": len(comparable), "agreement_groups": agreements,
        "agreement_rate": agreements / denominator if denominator else None,
        "agreement_given_valid_rate": agreements / len(comparable) if comparable else None,
        "paired_accuracy": paired_accuracy,
        "cyrillic_minus_latin_accuracy": (paired_accuracy["cyrillic"] - paired_accuracy["latin"] if denominator else None),
        "apostrophe_minus_latin_accuracy": (paired_accuracy["apostrophe"] - paired_accuracy["latin"] if denominator else None),
    }
    per_group = []
    for group_id, rows in grouped.items():
        is_complete = {row["variant"] for row in rows} == set(VARIANTS)
        all_valid = all(row["valid_format"] for row in rows)
        per_group.append({
            "group_id": group_id, "category": rows[0]["category"],
            "variants": [variant for variant in VARIANTS if any(r["variant"] == variant for r in rows)],
            "complete": is_complete,
            "all_variants_correct": all(row["correct"] for row in rows) if is_complete else None,
            "agreement": (all_valid and all(_strict_equal(rows[0]["parsed"], row["parsed"]) for row in rows[1:])) if is_complete else None,
        })
    return {
        "schema_version": "1.0", "run_label": run_label,
        "dataset_sha256": dataset_digest(dataset),
        "summary": _counts(per_item), "by_category": by_category,
        "by_variant": by_variant, "robustness": robustness,
        "macro_category_accuracy": sum(v["accuracy"] for v in by_category.values()) / len(by_category),
        "per_group": per_group, "per_item": per_item,
        "metric_notes": {
            "accuracy": "Correct items / all dataset items; missing, malformed and provider-error outputs fail.",
            "coverage": "Status=ok responses / all dataset items, including syntactically invalid answers.",
            "record_coverage": "Prediction records (including provider errors) / all dataset items.",
            "valid_json_rate": "Syntactically valid JSON values / all dataset items.",
            "valid_format_rate": "Strictly parsed JSON objects / all dataset items.",
            "all_variants_accuracy": "Complete groups with every variant correct / all complete dataset groups, including missing responses.",
            "agreement_rate": "Complete groups with three valid, identical objects / all complete dataset groups; agreement is not correctness.",
            "agreement_given_valid_rate": "Agreement / complete groups with three valid JSON-object responses; conditional diagnostic only.",
            "paired_accuracy": "Variant accuracy on complete dataset groups only, including missing/error responses as incorrect.",
            "independence": "Variants in one group are correlated and are not independent examples.",
            "matching": "Object key order and JSON whitespace are ignored; other values/types, strings, array order and keys must match exactly.",
        },
    }
