"""Offline tests of provider boundaries, credentials, and transport failures."""

import io
import json
import os
import unittest
import urllib.error
import urllib.request
from unittest.mock import Mock, patch

from uzbek_ai_eval import providers


SECRET = "unit-test-only-secret-never-persist"


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "ANTHROPIC_API_KEY": SECRET,
            "EVAL_TEST_KEY": SECRET,
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def config(self, provider="ollama", **changes):
        args = {"provider": provider, "model": "test-model"}
        if provider == "openai-compatible":
            args["base_url"] = "https://models.example.test/v1"
        args.update(changes)
        return providers.Config(**args)

    def mocked_generate(self, config, body):
        opener = Mock()
        opener.open.return_value = io.BytesIO(json.dumps(body).encode("utf-8"))
        with patch.object(providers.urllib.request, "build_opener", return_value=opener) as factory:
            result = providers.generate(config, "Faqat JSON qaytaring.")
        return result, opener, factory

    def test_credentials_are_headers_only(self):
        for name in ("anthropic", "openai-compatible"):
            with self.subTest(provider=name):
                config = self.config(name, api_key_env="EVAL_TEST_KEY")
                config.validate()
                self.assertIn(SECRET, " ".join(config.headers().values()))
                public = json.dumps(config.public_metadata())
                body = json.dumps(providers.request_body(config, "Ochiq savol"))
                self.assertNotIn(SECRET, public)
                self.assertNotIn(SECRET, body)

    def test_missing_or_newline_key_fails_before_network(self):
        for value in ("", SECRET + "\r\nInjected: yes"):
            with self.subTest(value=repr(value)), patch.dict(os.environ, {"EVAL_TEST_KEY": value}):
                with patch.object(providers.urllib.request, "build_opener") as factory:
                    with self.assertRaises(providers.ProviderError) as caught:
                        providers.generate(self.config("anthropic", api_key_env="EVAL_TEST_KEY"), "x")
                    factory.assert_not_called()
                    self.assertNotIn(SECRET, str(caught.exception))

    def test_rejects_credential_urls_and_remote_cleartext(self):
        urls = (
            "http://models.example.test/v1",
            "https://user:password@models.example.test/v1",
            "https://models.example.test/v1?api_key=" + SECRET,
            "https://models.example.test/v1#" + SECRET,
            "file:///tmp/model",
            "http://localhost.attacker.test/v1",
        )
        for url in urls:
            with self.subTest(url=url):
                with self.assertRaises(providers.ProviderError) as caught:
                    self.config("openai-compatible", base_url=url).validate()
                self.assertNotIn(SECRET, str(caught.exception))

    def test_permits_local_endpoints_including_ipv6(self):
        for base in ("http://localhost:11434", "http://127.0.0.1:11434", "http://[::1]:11434"):
            with self.subTest(base=base):
                config = self.config(base_url=base)
                config.validate()
                self.assertEqual(config.endpoint(), base + "/api/chat")

    def test_modern_claude_omits_unsupported_sampling_parameters(self):
        config = self.config("anthropic")
        config.validate()
        self.assertEqual(config.anthropic_version, "2026-10-21")
        body = providers.request_body(config, "Salom")
        self.assertTrue({"temperature", "top_p", "top_k"}.isdisjoint(body))
        with self.assertRaises(providers.ProviderError):
            self.config("anthropic", temperature=0).validate()

    def test_legacy_claude_sampling_requires_explicit_api_version(self):
        config = self.config("anthropic", anthropic_version="2023-06-01", temperature=0)
        config.validate()
        self.assertEqual(providers.request_body(config, "x")["temperature"], 0)

    def test_provider_requests_contain_prompts_without_gold_metadata(self):
        item = {"prompt": "G‘oya nima? Faqat JSON.",
                "expected": {"answer": "PRIVATE_GOLD_SENTINEL"},
                "rationale": "PRIVATE_RATIONALE_SENTINEL"}
        for name in ("ollama", "anthropic", "openai-compatible"):
            with self.subTest(provider=name):
                body = providers.request_body(self.config(name), item["prompt"])
                encoded = json.dumps(body, ensure_ascii=False)
                self.assertIn(item["prompt"], encoded)
                self.assertNotIn("PRIVATE_GOLD_SENTINEL", encoded)
                self.assertNotIn("PRIVATE_RATIONALE_SENTINEL", encoded)
                self.assertFalse(body.get("stream", False))
                self.assertEqual([m["content"] for m in body["messages"] if m["role"] == "user"],
                                 [item["prompt"]])

    def test_extracts_only_answer_text_from_each_provider(self):
        self.assertEqual(providers.extract_response("ollama", {
            "message": {"content": '{"answer": 2}', "thinking": "not an answer"}}), '{"answer": 2}')
        self.assertEqual(providers.extract_response("anthropic", {
            "content": [{"type": "thinking", "thinking": "not an answer"},
                        {"type": "text", "text": '{"answer":'},
                        {"type": "text", "text": " 2}"}]}), '{"answer": 2}')
        self.assertEqual(providers.extract_response("openai-compatible", {
            "choices": [{"message": {"content": '{"answer": 2}', "reasoning_content": "ignore"}}]}),
            '{"answer": 2}')

    def test_bad_or_empty_response_shapes_fail_loudly(self):
        cases = [
            ("ollama", {}), ("ollama", {"message": {"content": "  "}}),
            ("ollama", {"message": {"content": {"answer": 1}}}),
            ("anthropic", {"content": [{"type": "thinking", "thinking": "x"}]}),
            ("anthropic", {"content": None}),
            ("openai-compatible", {"choices": []}),
            ("openai-compatible", {"choices": [{"message": {"content": None}}]}),
        ]
        for name, body in cases:
            with self.subTest(provider=name, body=body):
                with self.assertRaises(providers.ProviderError):
                    providers.extract_response(name, body)

    def test_generate_uses_single_request_and_redirect_guard(self):
        result, opener, factory = self.mocked_generate(self.config("anthropic"), {
            "content": [{"type": "text", "text": '{"answer": 2}'}],
            "model": "test-model", "stop_reason": "end_turn", "usage": {"output_tokens": 5}})
        self.assertEqual(result["response"], '{"answer": 2}')
        self.assertFalse(result["truncated"])
        opener.open.assert_called_once()
        request = opener.open.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, "https://api.anthropic.com/v1/messages")
        self.assertTrue(any(isinstance(h, providers.NoRedirect) for h in factory.call_args.args))
        guard = providers.NoRedirect()
        self.assertIsNone(guard.redirect_request(request, None, 302, "Found", {}, "https://other.example"))

    def test_truncation_flags_survive_all_three_provider_adapters(self):
        cases = [
            ("anthropic", {"content": [{"type": "text", "text": '{"a":'}], "stop_reason": "max_tokens"}),
            ("ollama", {"message": {"content": '{"a":'}, "done": True, "done_reason": "length"}),
            ("openai-compatible", {"choices": [{"message": {"content": '{"a":'}, "finish_reason": "length"}]}),
        ]
        for name, body in cases:
            with self.subTest(provider=name):
                result, _, _ = self.mocked_generate(self.config(name), body)
                self.assertTrue(result["truncated"])

    def test_unfinished_ollama_message_cannot_be_reported_as_complete(self):
        result, _, _ = self.mocked_generate(self.config(), {
            "message": {"content": '{"answer": 2}'}, "done": False,
        })
        self.assertTrue(result["truncated"])
        self.assertIs(result["provider_metadata"]["done"], False)

    def test_malformed_http_envelopes_are_rejected_without_echoing_the_payload(self):
        payloads = (
            b'{"message":{"content":"ok"},"message":{"content":"'
            + SECRET.encode() + b'"}}',
            b'{"message":{"content":"' + SECRET.encode() + b'\\ud800"}}',
        )
        for payload in payloads:
            with self.subTest(payload=payload):
                opener = Mock()
                opener.open.return_value = io.BytesIO(payload)
                with patch.object(providers.urllib.request, "build_opener", return_value=opener):
                    with self.assertRaises(providers.ProviderError) as caught:
                        providers.generate(self.config(), "x")
                self.assertNotIn(SECRET, str(caught.exception))
                self.assertNotIn("\\ud800", str(caught.exception))

    def test_remote_debug_fields_do_not_enter_run_provenance(self):
        body = {"content": [{"type": "text", "text": '{"ok": true}'}],
                "model": "model-revision", "stop_reason": "end_turn", "usage": {"output_tokens": 4},
                "debug": SECRET, "request_headers": {"x-api-key": SECRET}}
        result, _, _ = self.mocked_generate(self.config("anthropic"), body)
        self.assertNotIn(SECRET, json.dumps(result))
        self.assertEqual(result["provider_metadata"]["model"], "model-revision")

    def test_http_errors_never_echo_remote_body_or_reason(self):
        error = urllib.error.HTTPError("https://models.example.test/" + SECRET, 401,
                                       "Secret echoed: " + SECRET, {}, io.BytesIO(SECRET.encode()))
        opener = Mock()
        opener.open.side_effect = error
        with patch.object(providers.urllib.request, "build_opener", return_value=opener):
            with self.assertRaises(providers.ProviderError) as caught:
                providers.generate(self.config(), "x")
        self.assertIn("401", str(caught.exception))
        self.assertNotIn(SECRET, str(caught.exception))
        opener.open.assert_called_once()

    def test_connection_error_details_are_redacted(self):
        opener = Mock()
        opener.open.side_effect = urllib.error.URLError("request key=" + SECRET)
        with patch.object(providers.urllib.request, "build_opener", return_value=opener):
            with self.assertRaises(providers.ProviderError) as caught:
                providers.generate(self.config(), "x")
        self.assertNotIn(SECRET, str(caught.exception))

    def test_non_json_and_oversize_transport_responses_are_rejected(self):
        for payload in (b"<html>provider unavailable</html>", b"x" * (4 * 1024 * 1024 + 1)):
            with self.subTest(length=len(payload)):
                opener = Mock()
                opener.open.return_value = io.BytesIO(payload)
                with patch.object(providers.urllib.request, "build_opener", return_value=opener):
                    with self.assertRaises(providers.ProviderError):
                        providers.generate(self.config(), "x")


if __name__ == "__main__":
    unittest.main()
