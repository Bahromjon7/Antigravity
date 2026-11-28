"""Offline integration tests of persisted runs and model-facing exports."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from uzbek_ai_eval.cli import main
from uzbek_ai_eval.core import load_dataset
from uzbek_ai_eval.providers import ProviderError


class CLIIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)
        self.root = Path(self.workspace.name)

    def invoke(self, *arguments):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(list(map(str, arguments)))
        return code, stdout.getvalue(), stderr.getvalue()

    def pack(self):
        rows = load_dataset()[:3]
        path = self.root / "dataset.jsonl"
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        return path, rows

    def test_validate_reports_base_scenarios_separately_from_instances(self):
        code, stdout, _ = self.invoke("validate")
        self.assertEqual(code, 0)
        result = json.loads(stdout)
        self.assertEqual(result["base_scenarios"], 30)
        self.assertEqual(result["prompt_instances"], 90)
        self.assertEqual(len(result["dataset_sha256"]), 64)

    def test_export_has_only_id_and_messages_and_never_gold_metadata(self):
        path, rows = self.pack()
        for row in rows:
            row["expected"] = {"answer": "GOLD_PRIVATE_SENTINEL"}
            row["rationale"] = "RATIONALE_PRIVATE_SENTINEL"
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        output = self.root / "prompts.jsonl"
        code, _, _ = self.invoke("export", "--dataset", path, "--output", output, "--limit-groups", 1)
        self.assertEqual(code, 0)
        raw = output.read_text(encoding="utf-8")
        self.assertNotIn("GOLD_PRIVATE_SENTINEL", raw)
        self.assertNotIn("RATIONALE_PRIVATE_SENTINEL", raw)
        exported = [json.loads(line) for line in raw.splitlines()]
        self.assertEqual(len(exported), 3)
        for source, record in zip(rows, exported):
            self.assertEqual(set(record), {"id", "messages"})
            self.assertEqual([message["role"] for message in record["messages"]], ["system", "user"])
            self.assertEqual(record["messages"][1]["content"], source["prompt"])

    def test_export_refuses_to_overwrite_existing_file(self):
        output = self.root / "existing.jsonl"
        output.write_text("preserve me", encoding="utf-8")
        code, _, stderr = self.invoke("export", "--output", output)
        self.assertEqual(code, 2)
        self.assertIn("Error:", stderr)
        self.assertEqual(output.read_text(encoding="utf-8"), "preserve me")

    def test_demo_then_score_reproduces_metrics_and_preserves_honest_labels(self):
        output = self.root / "demo"
        with patch("uzbek_ai_eval.cli.generate") as generate:
            code, _, _ = self.invoke("demo", "--limit-groups", 2, "--out", output)
        self.assertEqual(code, 0)
        generate.assert_not_called()
        original = json.loads((output / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(original["metadata"]["evidence_type"], "simulated_fixture")
        self.assertEqual(original["summary"]["total"], 6)
        self.assertEqual(original["metadata"]["base_scenarios"], 2)
        self.assertEqual(original["robustness"]["complete_groups"], 2)
        self.assertIn("SIMULATED DEMO", (output / "report.html").read_text(encoding="utf-8"))
        replay = self.root / "replay"
        code, _, _ = self.invoke("score", "--dataset", output / "dataset.jsonl", "--predictions", output / "predictions.jsonl", "--out", replay)
        self.assertEqual(code, 0)
        rerun = json.loads((replay / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(original["summary"], rerun["summary"])
        self.assertEqual(original["dataset_sha256"], rerun["dataset_sha256"])
        self.assertEqual(rerun["metadata"]["evidence_type"], "imported_unverified")

    def test_existing_run_is_never_overwritten(self):
        output = self.root / "existing"
        output.mkdir()
        sentinel = output / "report.json"
        sentinel.write_text("existing run", encoding="utf-8")
        code, _, _ = self.invoke("demo", "--out", output)
        self.assertEqual(code, 2)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "existing run")

    def test_bad_dataset_fails_before_creating_output(self):
        path = self.root / "invalid.jsonl"
        path.write_text('{"id":"x","id":"y"}\n', encoding="utf-8")
        output = self.root / "bad-run"
        code, _, stderr = self.invoke("demo", "--dataset", path, "--out", output)
        self.assertEqual(code, 2)
        self.assertIn("Duplicate JSON key", stderr)
        self.assertFalse(output.exists())

    def test_bad_provider_configuration_never_creates_run_or_calls_model(self):
        output = self.root / "bad-provider"
        with patch("uzbek_ai_eval.cli.generate") as generate:
            code, _, _ = self.invoke("run", "--provider", "openai-compatible", "--model", "test", "--base-url", "http://example.test/v1", "--out", output)
        self.assertEqual(code, 2)
        self.assertFalse(output.exists())
        generate.assert_not_called()

    def test_run_keeps_provider_failures_and_truncation_in_full_denominator(self):
        path, rows = self.pack()
        output = self.root / "mocked-run"
        responses = [
            {"response": json.dumps(rows[0]["expected"])},
            ProviderError("Simulated unavailable provider"),
            {"response": json.dumps(rows[2]["expected"]), "truncated": True},
        ]
        with patch("uzbek_ai_eval.cli.generate", side_effect=responses) as generate:
            code, _, _ = self.invoke("run", "--dataset", path, "--provider", "ollama", "--model", "test-only", "--out", output)
        self.assertEqual(code, 1)
        self.assertEqual(generate.call_count, 3)
        self.assertEqual([call.args[1] for call in generate.call_args_list], [row["prompt"] for row in rows])
        report = json.loads((output / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["summary"]["total"], 3)
        self.assertEqual(report["summary"]["errors"], 2)
        self.assertEqual(report["summary"]["correct"], 1)
        self.assertAlmostEqual(report["summary"]["accuracy"], 1 / 3)
        self.assertEqual(report["robustness"]["all_variants_accuracy"], 0)
        saved = [json.loads(line) for line in (output / "predictions.jsonl").read_text().splitlines()]
        self.assertEqual([row["status"] for row in saved], ["ok", "error", "error"])

    def test_accuracy_gate_leaves_reviewable_report_on_failure(self):
        path, rows = self.pack()
        predictions = self.root / "answers.jsonl"
        predictions.write_text(json.dumps({"id": rows[0]["id"], "response": json.dumps(rows[0]["expected"])}) + "\n", encoding="utf-8")
        output = self.root / "threshold-run"
        code, _, _ = self.invoke("score", "--dataset", path, "--predictions", predictions, "--min-accuracy", "0.8", "--out", output)
        self.assertEqual(code, 1)
        report = json.loads((output / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["summary"]["missing"], 2)
        self.assertTrue((output / "report.html").exists())

    def test_unknown_prediction_id_fails_without_output_directory(self):
        path, _ = self.pack()
        predictions = self.root / "wrong-id.jsonl"
        predictions.write_text(json.dumps({"id": "unrelated-id", "response": "{}"}), encoding="utf-8")
        output = self.root / "wrong-id-run"
        code, _, stderr = self.invoke("score", "--dataset", path, "--predictions", predictions, "--out", output)
        self.assertEqual(code, 2)
        self.assertIn("Unknown prediction ids", stderr)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
