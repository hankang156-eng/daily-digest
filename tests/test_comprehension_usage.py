"""Token usage and estimated cost for comprehension calls.

The cache stores only the final answer, so spend was invisible: thinking tokens
are billed as output and never kept. Every billed response now records its
usage, the run prints a total, and the records append to a JSONL ledger.
"""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.comprehension import llm
from tests.test_comprehension import _FakeClient, _FakeResponse


def _billed(text, input_tokens, output_tokens, stop_reason="end_turn", cache_read=0, cache_write=0):
    response = _FakeResponse(text, stop_reason=stop_reason)
    response.usage = SimpleNamespace(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_input_tokens=cache_read,
        cache_creation_input_tokens=cache_write,
    )
    return response


class UsageTests(unittest.TestCase):
    def _client(self, responses, model="claude-sonnet-5"):
        return llm.ClaudeClient(
            model=model, cache={}, cache_path=None, verbose=False, client=_FakeClient(responses)
        )

    def test_usage_and_cost_accumulate_across_calls(self):
        client = self._client([_billed("a", 10_000, 2_000), _billed("b", 5_000, 1_000)])
        client.complete("p1", label="triage")
        client.complete("p2", label="narrative")

        self.assertEqual(client.usage["input_tokens"], 15_000)
        self.assertEqual(client.usage["output_tokens"], 3_000)
        # Sonnet 5: $2 in / $10 out per million tokens.
        self.assertAlmostEqual(client.cost_usd, 15_000 * 2 / 1e6 + 3_000 * 10 / 1e6)
        self.assertEqual([r["label"] for r in client.usage_records], ["triage", "narrative"])

    def test_opus_uses_its_own_prices(self):
        client = self._client([_billed("essay", 16_000, 8_000)], model="claude-opus-5")
        client.complete("p", label="weekly")
        self.assertAlmostEqual(client.cost_usd, 16_000 * 5 / 1e6 + 8_000 * 25 / 1e6)

    def test_refused_and_unparseable_responses_are_still_billed(self):
        schema = {"type": "object"}
        client = self._client([
            _billed("", 1_000, 50, stop_reason="refusal"),
            _billed("not json", 1_000, 200),
        ])
        self.assertIsNone(client.complete("p1"))
        self.assertIsNone(client.complete("p2", schema=schema))
        self.assertEqual(client.usage["input_tokens"], 2_000)
        self.assertEqual(len(client.usage_records), 2)

    def test_cache_hits_and_failed_requests_cost_nothing(self):
        client = self._client([_billed("a", 1_000, 100), RuntimeError("400 credit balance too low")])
        client.complete("same")
        client.complete("same")  # full-result cache hit, no request
        client.complete("other")  # request raised, nothing billed
        self.assertEqual(len(client.usage_records), 1)
        self.assertEqual(client.usage["input_tokens"], 1_000)

    def test_unknown_model_records_tokens_without_a_cost(self):
        client = self._client([_billed("a", 1_000, 100)], model="claude-future-9")
        client.complete("p")
        self.assertEqual(client.usage["input_tokens"], 1_000)
        self.assertIsNone(client.usage_records[0]["cost_usd"])
        self.assertIn("1,000", client.usage_summary())

    def test_save_usage_appends_jsonl_with_the_tag_and_clears_the_buffer(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "usage.jsonl"
            client = self._client([_billed("a", 1_000, 100), _billed("b", 2_000, 200)])
            client.tag = "2026-12-06"
            client.complete("p1", label="triage")
            client.save_usage(path)
            client.complete("p2", label="weekly")
            client.save_usage(path)

            rows = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual([r["label"] for r in rows], ["triage", "weekly"])
        self.assertTrue(all(r["tag"] == "2026-12-06" for r in rows))
        self.assertEqual(rows[0]["model"], "claude-sonnet-5")
        self.assertEqual(client.usage_records, [])

    def test_save_usage_with_nothing_billed_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "usage.jsonl"
            self._client([]).save_usage(path)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
