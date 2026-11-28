"""Adversarial contract tests for deterministic scoring and honest denominators."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from uzbek_ai_eval.core import (
    ValidationError, dataset_digest, load_dataset, load_predictions,
    score, strict_json_loads, validate_dataset,
)


def item(variant="latin", group="example-01", expected=None):
    return {
        "id": f"{group}-{variant}", "group_id": group, "category": "arithmetic",
        "variant": variant, "prompt": "Ikki va uchni qo‘shing. Faqat JSON qaytaring.",
        "expected": {"answer": 5} if expected is None else expected,
        "rationale": "Two plus three is five.",
        "provenance": {"source": "original_synthetic", "review_status": "unreviewed", "license": "CC0-1.0"},
        "tags": ["addition"],
    }


def group(expected=None):
    return [item(variant, expected=expected) for variant in ("latin", "cyrillic", "apostrophe")]


def predictions(items, response='{"answer": 5}'):
    return {row["id"]: {"response": response} for row in items}


class StrictJSONTests(unittest.TestCase):
    def test_rejects_duplicate_keys_at_every_depth(self):
        for text in ('{"x": 1, "x": 2}', '{"nested":{"x":1,"x":1}}'):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                strict_json_loads(text)

    def test_rejects_nonfinite_and_overflow_numbers(self):
        for value in ("NaN", "Infinity", "-Infinity", "1e9999", "-1e9999"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                strict_json_loads('{"x":' + value + '}')

    def test_rejects_fences_comments_and_trailing_prose(self):
        for text in ('```json\n{"x":1}\n```', '{"x":1} done', "{'x': 1}", '{/* x */ "x":1}', '{"x":1,}'):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                strict_json_loads(text)

    def test_unicode_and_whitespace_are_preserved(self):
        self.assertEqual(strict_json_loads(' \n {"x": "Ўзбек o‘"} \t'), {"x": "Ўзбек o‘"})

    def test_rejects_unpaired_surrogate(self):
        with self.assertRaises(ValidationError):
            strict_json_loads('"\\ud800"')

    def test_rejects_non_string_input(self):
        with self.assertRaises(ValidationError):
            strict_json_loads({"answer": 5})


class DatasetTests(unittest.TestCase):
    def test_partial_groups_are_allowed(self):
        validate_dataset([item()])

    def test_empty_dataset_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_dataset([])

    def test_duplicate_ids_are_rejected(self):
        with self.assertRaises(ValidationError):
            validate_dataset([item(), item()])

    def test_repeated_variant_with_distinct_id_is_rejected(self):
        rows = [item(), item()]
        rows[1]["id"] = "another-id"
        with self.assertRaises(ValidationError):
            validate_dataset(rows)

    def test_expected_and_category_must_match_within_group(self):
        for field, value in (("expected", {"answer": True}), ("category", "logic")):
            rows = group()
            rows[-1][field] = value
            with self.subTest(field=field), self.assertRaises(ValidationError):
                validate_dataset(rows)

    def test_metadata_and_object_gold_are_required(self):
        for field, value in (("expected", []), ("prompt", " "), ("rationale", ""), ("provenance", {}), ("tags", [1]), ("variant", "unknown"), ("id", "../unsafe")):
            row = item()
            row[field] = value
            with self.subTest(field=field), self.assertRaises(ValidationError):
                validate_dataset([row])

    def test_python_only_or_nonfinite_gold_is_rejected(self):
        for value in (float("nan"), float("inf"), (1, 2), {1: "non-string-key"}):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_dataset([item(expected={"answer": value})])

    def test_hash_is_key_order_invariant_content_sensitive(self):
        original = [item()]
        reordered = [{key: value for key, value in reversed(list(original[0].items()))}]
        self.assertEqual(dataset_digest(original), dataset_digest(reordered))
        changed = deepcopy(original)
        changed[0]["prompt"] += " New instruction."
        self.assertNotEqual(dataset_digest(original), dataset_digest(changed))

    def test_jsonl_loader_reports_line_and_validates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.jsonl"
            path.write_text(json.dumps(item()) + '\n{"id":1,"id":2}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValidationError, "line 2"):
                load_dataset(path)
            path.write_text(json.dumps(item(), ensure_ascii=False) + "\n", encoding="utf-8")
            self.assertEqual(load_dataset(path), [item()])


class PredictionTests(unittest.TestCase):
    def test_loader_rejects_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "predictions.jsonl"
            row = json.dumps({"id": "example-01-latin", "response": "{}"})
            path.write_text(row + "\n" + row + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValidationError, "Duplicate prediction"):
                load_predictions(path)

    def test_loader_accepts_empty_file_and_error_record(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "predictions.jsonl"
            path.write_text("", encoding="utf-8")
            self.assertEqual(load_predictions(path), {})
            path.write_text(json.dumps({"id": "example-01-latin", "status": "error", "error": "timeout"}), encoding="utf-8")
            self.assertEqual(load_predictions(path)["example-01-latin"]["status"], "error")

    def test_bad_status_type_id_or_latency_fails_fast(self):
        rows = [item()]
        for record in ({"status": "missing"}, {"response": {}}, {"response": "{}", "id": "wrong"}, {"response": "{}", "latency_ms": -1}, {"response": "{}", "latency_ms": True}):
            with self.subTest(record=record), self.assertRaises(ValidationError):
                score(rows, {rows[0]["id"]: record})

    def test_unknown_ids_fail_instead_of_silently_ignoring(self):
        with self.assertRaisesRegex(ValidationError, "Unknown prediction"):
            score([item()], {"unknown-id": {"response": "{}"}})


class ScoringTests(unittest.TestCase):
    def test_semantic_key_order_and_whitespace_pass(self):
        rows = [item(expected={"a": 1, "b": [2, 3]})]
        result = score(rows, predictions(rows, '  {"b": [2, 3], "a": 1}\n'))
        self.assertEqual(result["summary"]["accuracy"], 1.0)

    def test_bool_float_string_extra_keys_and_array_order_do_not_pass(self):
        for expected, response in (
            ({"answer": 1}, '{"answer":true}'),
            ({"answer": 1}, '{"answer":1.0}'),
            ({"answer": 1}, '{"answer":"1"}'),
            ({"answer": 1}, '{"answer":1,"extra":0}'),
            ({"answer": [1, 2]}, '{"answer":[2,1]}'),
            ({"answer": "o‘"}, '{"answer":"o\u0027"}'),
        ):
            rows = [item(expected=expected)]
            with self.subTest(response=response):
                self.assertEqual(score(rows, predictions(rows, response))["summary"]["correct"], 0)

    def test_nested_boolean_number_mismatch_does_not_pass(self):
        rows = [item(expected={"answer": [{"value": 1}]})]
        self.assertEqual(score(rows, predictions(rows, '{"answer":[{"value":true}]}'))["summary"]["correct"], 0)

    def test_syntax_valid_scalar_is_not_valid_object_format(self):
        rows = [item()]
        result = score(rows, predictions(rows, "5"))
        self.assertEqual(result["summary"]["valid_json"], 1)
        self.assertEqual(result["summary"]["valid_format"], 0)
        self.assertEqual(result["summary"]["correct"], 0)

    def test_missing_errors_invalid_json_stay_in_denominator(self):
        rows = group() + [item(group="example-02")]
        preds = {rows[0]["id"]: {"response": '{"answer":5}'}, rows[1]["id"]: {"response": "not json"}, rows[2]["id"]: {"status": "error", "error": "timeout"}}
        result = score(rows, preds)
        summary = result["summary"]
        self.assertEqual((summary["total"], summary["answered"], summary["errors"], summary["missing"]), (4, 2, 1, 1))
        self.assertEqual(summary["accuracy"], 0.25)
        self.assertEqual(summary["coverage"], 0.5)
        self.assertEqual(summary["record_coverage"], 0.75)
        self.assertEqual(summary["valid_json_rate"], 0.25)
        self.assertEqual(result["robustness"]["all_variants_accuracy"], 0.0)

    def test_fully_correct_group_is_robust(self):
        rows = group()
        robust = score(rows, predictions(rows))["robustness"]
        self.assertEqual(robust["complete_groups"], 1)
        self.assertEqual(robust["all_variants_accuracy"], 1.0)
        self.assertEqual(robust["agreement_rate"], 1.0)

    def test_consistently_wrong_is_agreement_but_not_correct(self):
        rows = group()
        robust = score(rows, predictions(rows, '{"answer":999}'))["robustness"]
        self.assertEqual(robust["agreement_rate"], 1.0)
        self.assertEqual(robust["all_variants_accuracy"], 0.0)

    def test_missing_variant_cannot_inflate_robust_success(self):
        rows = group()
        result = score(rows, predictions(rows[:2]))
        self.assertAlmostEqual(result["summary"]["accuracy"], 2 / 3)
        self.assertEqual(result["robustness"]["eligible_groups"], 1)
        self.assertEqual(result["robustness"]["all_variants_accuracy"], 0.0)
        self.assertEqual(result["robustness"]["agreement_rate"], 0.0)
        self.assertIsNone(result["robustness"]["agreement_given_valid_rate"])

    def test_partial_dataset_has_no_claimed_group_robustness(self):
        rows = group()[:2]
        robust = score(rows, predictions(rows))["robustness"]
        self.assertEqual(robust["incomplete_groups"], 1)
        self.assertEqual(robust["complete_groups"], 0)
        self.assertIsNone(robust["all_variants_accuracy"])
        self.assertIsNone(robust["cyrillic_minus_latin_accuracy"])

    def test_paired_variant_delta_uses_same_complete_groups(self):
        rows = group()
        preds = predictions(rows)
        preds[rows[1]["id"]]["response"] = '{"answer":4}'
        robust = score(rows, preds)["robustness"]
        self.assertEqual(robust["cyrillic_minus_latin_accuracy"], -1.0)
        self.assertEqual(robust["apostrophe_minus_latin_accuracy"], 0.0)

    def test_html_payload_is_plain_data(self):
        text = '<script>alert("x")</script>'
        rows = [item(expected={"answer": text})]
        result = score(rows, predictions(rows, json.dumps({"answer": text})), run_label=text)
        self.assertEqual(result["summary"]["correct"], 1)
        self.assertEqual(result["run_label"], text)
        self.assertEqual(result["per_item"][0]["parsed"]["answer"], text)


if __name__ == "__main__":
    unittest.main()
