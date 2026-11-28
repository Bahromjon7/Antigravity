"""Report output must safely display untrusted model text and honest provenance."""

from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import unittest

from uzbek_ai_eval.reports import render_html, write_reports


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)

    def handle_data(self, data):
        self.text.append(data)


def example_report():
    return {
        "run_label": "Offline test",
        "dataset_sha256": "test-digest",
        "summary": {"accuracy": 0.5, "coverage": 1.0, "valid_json_rate": 1.0,
                    "valid_format_rate": 1.0, "total": 2},
        "by_category": {"grounded_qa": {"correct": 1, "total": 2, "accuracy": 0.5}},
        "by_variant": {"latin": {"correct": 1, "total": 2, "accuracy": 0.5}},
        "robustness": {"all_variants_correct": 0},
        "metadata": {"evidence_type": "simulated_fixture"},
        "per_item": [{"id": "example-latin", "correct": False, "reason": "wrong_answer",
                      "expected": {"answer": "G‘oya"}, "response": '{"answer": "Boshqa"}'}],
    }


class ReportTests(unittest.TestCase):
    def test_untrusted_model_text_labels_and_metadata_cannot_inject_html(self):
        hostile = '</title><script>alert("x")</script><img src=x onerror=alert(1)>&'
        report = example_report()
        report["run_label"] = hostile
        report["metadata"]["model"] = hostile
        report["per_item"][0].update(id=hostile, reason=hostile, response=hostile,
                                      expected={"answer": hostile})
        report["by_category"] = {hostile: {"correct": 1, "total": 2, "accuracy": 0.5}}
        report["by_variant"] = {hostile: {"correct": 1, "total": 2, "accuracy": 0.5}}
        rendered = render_html(report)
        parsed = Tags()
        parsed.feed(rendered)
        self.assertNotIn("script", parsed.tags)
        self.assertNotIn("img", parsed.tags)
        self.assertNotIn("iframe", parsed.tags)
        self.assertIn(hostile, "".join(parsed.text))
        self.assertIn("Content-Security-Policy", rendered)
        self.assertIn("default-src 'none'", rendered)

    def test_demo_is_prominently_identified_without_inference_claim(self):
        parsed = Tags()
        parsed.feed(render_html(example_report()))
        text = " ".join(parsed.text)
        self.assertIn("SIMULATED DEMO", text)
        self.assertIn("not outputs from any AI model", text)
        self.assertIn("Independent native-Uzbek review pending", text)

    def test_non_demo_report_still_explains_seed_set_limitations(self):
        report = example_report()
        report["metadata"]["evidence_type"] = "model_run"
        parsed = Tags()
        parsed.feed(render_html(report))
        text = " ".join(parsed.text)
        self.assertIn("SEED REGRESSION REPORT", text)
        self.assertIn("does not establish general model ability", text)
        self.assertNotIn("SIMULATED DEMO", text)

    def test_missing_response_and_empty_robustness_render_without_fake_success(self):
        report = example_report()
        report["per_item"][0]["response"] = None
        report["robustness"] = {}
        rendered = render_html(report)
        self.assertIn("(no response)", rendered)
        self.assertIn("Missing and errored outputs count as failures", rendered)
        self.assertIn("G‘oya", rendered)

    def test_saved_machine_report_preserves_original_text_while_html_escapes_it(self):
        report = example_report()
        report["per_item"][0]["response"] = '<script>not executable output</script>'
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            write_reports(report, output)
            self.assertEqual(json.loads((output / "report.json").read_text(encoding="utf-8")), report)
            html = (output / "report.html").read_text(encoding="utf-8")
            self.assertIn("&lt;script&gt;not executable output&lt;/script&gt;", html)
            self.assertNotIn("<script>", html)


if __name__ == "__main__":
    unittest.main()
