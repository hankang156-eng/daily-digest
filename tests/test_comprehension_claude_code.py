"""The comprehension layer can run on the claude.ai plan through Claude Code.

An `sk-ant-api` key bills an API Console organization; the plan's usage is only
reachable through Claude Code's own login. backend="claude-code" sends each call
through `claude -p` with plugins, MCP servers, skills and settings stripped (they
otherwise add ~55k tokens of context to every call), and falls back to the API
for the rest of the run if the CLI cannot answer.
"""

import json
import subprocess
import unittest

from src.comprehension import llm
from tests.test_comprehension import _FakeClient, _FakeResponse

SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["a"], "properties": {"a": {"type": "integer"}}}


def _cli_result(structured=None, result="", is_error=False, usage=None):
    payload = {
        "type": "result",
        "subtype": "error_during_execution" if is_error else "success",
        "is_error": is_error,
        "result": result,
        "usage": usage or {"input_tokens": 2, "cache_creation_input_tokens": 1_400,
                           "cache_read_input_tokens": 9_000, "output_tokens": 300},
    }
    if structured is not None:
        payload["structured_output"] = structured
    return json.dumps(payload)


class _Runner:
    """Stands in for subprocess.run and records each invocation."""

    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        code, stdout = out
        return subprocess.CompletedProcess(args, code, stdout=stdout, stderr="boom" if code else "")


class ClaudeCodeBackendTests(unittest.TestCase):
    def _client(self, runner, api_responses=(), **kwargs):
        api = _FakeClient(list(api_responses))
        client = llm.ClaudeClient(
            model="claude-sonnet-5", cache={}, cache_path=None, verbose=False,
            client=api, backend="claude-code", runner=runner, claude_bin="/bin/claude", **kwargs,
        )
        return client, api

    def test_schema_call_runs_claude_p_on_the_plan_and_returns_structured_output(self):
        runner = _Runner([(0, _cli_result(structured={"a": 1}))])
        client, api = self._client(runner)

        self.assertEqual(client.complete("the prompt", system="sys", schema=SCHEMA, effort="low", label="triage"), {"a": 1})
        args, kwargs = runner.calls[0]
        self.assertEqual(args[0], "/bin/claude")
        self.assertIn("-p", args)
        for flag, value in (("--model", "claude-sonnet-5"), ("--effort", "low"),
                            ("--system-prompt", "sys"), ("--output-format", "json"),
                            ("--json-schema", json.dumps(SCHEMA))):
            self.assertEqual(args[args.index(flag) + 1], value, flag)
        for flag in ("--restricted", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"):
            self.assertIn(flag, args)
        self.assertEqual(args[args.index("--tools") + 1], "")
        self.assertEqual(kwargs["input"], "the prompt")
        # The API key in .env would otherwise make Claude Code bill the API.
        self.assertNotIn("ANTHROPIC_API_KEY", kwargs["env"])
        self.assertNotIn("ANTHROPIC_AUTH_TOKEN", kwargs["env"])
        self.assertEqual(api.messages.requests, [])
        record = client.usage_records[0]
        self.assertEqual((record["backend"], record["label"]), ("claude-code", "triage"))
        self.assertEqual(record["cache_read_input_tokens"], 9_000)

    def test_text_call_returns_the_result_text(self):
        client, _ = self._client(_Runner([(0, _cli_result(result="  hello  "))]))
        self.assertEqual(client.complete("p"), "hello")

    def test_cli_failure_falls_back_to_the_api_for_the_rest_of_the_run(self):
        runner = _Runner([(1, "")])
        client, api = self._client(runner, api_responses=[_FakeResponse("from api 1"), _FakeResponse("from api 2")])

        self.assertEqual(client.complete("p1"), "from api 1")
        self.assertEqual(client.complete("p2"), "from api 2")
        self.assertEqual(len(runner.calls), 1)  # not retried once it failed
        self.assertEqual(len(api.messages.requests), 2)

    def test_error_result_and_missing_binary_also_fall_back(self):
        for outcome in ((0, _cli_result(is_error=True, result="usage limit reached")),
                        FileNotFoundError("claude")):
            client, api = self._client(_Runner([outcome]), api_responses=[_FakeResponse("api")])
            self.assertEqual(client.complete("p"), "api")

    def test_without_api_fallback_a_cli_failure_returns_none(self):
        client, api = self._client(_Runner([(1, "")]), api_fallback=False)
        self.assertIsNone(client.complete("p"))
        self.assertEqual(api.messages.requests, [])

    def test_cache_hit_never_runs_the_cli(self):
        runner = _Runner([(0, _cli_result(result="once"))])
        client, _ = self._client(runner)
        client.complete("same")
        client.complete("same")
        self.assertEqual(len(runner.calls), 1)

    def test_api_backend_is_unchanged_and_never_runs_the_cli(self):
        runner = _Runner([])
        client = llm.ClaudeClient(cache={}, cache_path=None, verbose=False,
                                  client=_FakeClient([_FakeResponse("api")]), runner=runner)
        self.assertEqual(client.complete("p"), "api")
        self.assertEqual(runner.calls, [])


if __name__ == "__main__":
    unittest.main()
