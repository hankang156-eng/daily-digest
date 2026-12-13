"""Claude client for the comprehension passes.

Uses the official `anthropic` SDK rather than the raw-HTTP pattern the digest's
Gemini/Claude overview calls use (daily_digest._gemini_generate,
_call_claude_summary). The SDK already provides what those hand-roll: automatic
retry with exponential backoff on 408/409/429/5xx, typed exceptions, and
guaranteed-valid JSON via output_config.format. What it does not provide, and
what this module adds, is a full-result cache and a per-run circuit breaker.

Model/param notes for the current models (claude-sonnet-5 / claude-opus-5):
  * `temperature`, `top_p`, `top_k` are rejected with a 400 - steer by prompt.
  * `thinking.budget_tokens` is rejected; adaptive thinking is the default.
    Depth is controlled by output_config.effort instead.
  * `max_tokens` caps thinking AND response text together, so leave headroom.
  * A request can come back with stop_reason == "refusal" and empty content;
    check it before reading blocks.
"""

import datetime
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

from .paths import CACHE_FILE, USAGE_FILE
from .store import load_json, write_json

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False
    anthropic = None

# Bump when a prompt, schema, or generation param changes so stale cached
# results are not reused (mirrors daily_digest.OVERVIEW_CACHE_VERSION).
COMPREHENSION_CACHE_VERSION = "v1"

# Daily passes (triage, per-item context, thread narrative) run on Sonnet;
# the weekly synthesis essay runs on Opus.
DEFAULT_DAILY_MODEL = "claude-sonnet-5"
DEFAULT_WEEKLY_MODEL = "claude-opus-5"

DEFAULT_MAX_TOKENS = 16000
DEFAULT_EFFORT = "medium"
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")

# The SDK retries 408/409/429/5xx itself; this is just a higher ceiling than its
# default of 2. The breaker is for hard failures the SDK has already given up on.
MAX_RETRIES = 4
FAILURE_LIMIT = 3

# USD per million tokens (input, output), first-party API rates. Output includes
# thinking tokens, which are billed but never returned - the bulk of the spend.
# A model missing here still has its tokens recorded, just with no cost.
PRICES_PER_MTOK = {
    "claude-sonnet-5": (2.00, 10.00),
    "claude-opus-5": (5.00, 25.00),
}
CACHE_READ_MULTIPLIER = 0.1
CACHE_WRITE_MULTIPLIER = 1.25
USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")

# backend="claude-code" runs each call through `claude -p`, which bills the
# claude.ai plan via Claude Code's own login instead of an API Console org.
# Without the isolation flags Claude Code sends every plugin, MCP tool and skill
# along (measured: ~55k tokens of context for a two-line prompt, vs ~1.4k with
# them). No --bare: it skips the Keychain, which is where the plan login lives.
BACKENDS = ("api", "claude-code")
CLAUDE_CODE_TIMEOUT = 900  # seconds; the weekly Opus essay is the slow one
CLAUDE_CODE_ISOLATION = [
    "--tools", "",
    "--restricted",
    "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
    "--disable-slash-commands",
    "--setting-sources", "",
    "--exclude-dynamic-system-prompt-sections",
    "--no-session-persistence",
]
# Present in the run's environment because run_digest.sh sources .env; Claude
# Code would bill the API with them rather than use the plan login.
CLAUDE_CODE_STRIPPED_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


def find_claude_bin():
    """The Claude Code CLI. launchd's PATH omits ~/.local/bin, so check it directly."""
    found = shutil.which("claude")
    if found:
        return found
    fallback = Path.home() / ".local" / "bin" / "claude"
    return str(fallback) if fallback.exists() else None


def estimate_cost(model, usage):
    """Estimated USD for one response's usage dict, or None for an unpriced model."""
    prices = PRICES_PER_MTOK.get(model)
    if not prices:
        return None
    price_in, price_out = prices
    return (
        usage.get("input_tokens", 0) * price_in
        + usage.get("cache_read_input_tokens", 0) * price_in * CACHE_READ_MULTIPLIER
        + usage.get("cache_creation_input_tokens", 0) * price_in * CACHE_WRITE_MULTIPLIER
        + usage.get("output_tokens", 0) * price_out
    ) / 1_000_000


class ClaudeClient:
    """Cached, breaker-guarded wrapper around messages.create.

    Pass `cache={}` (or a dict) to keep a run entirely in memory; pass
    `cache_path=` to point at a different cache file. Both make this testable
    without network or disk.
    """

    def __init__(
        self,
        model=DEFAULT_DAILY_MODEL,
        cache=None,
        cache_path=CACHE_FILE,
        effort=DEFAULT_EFFORT,
        max_retries=MAX_RETRIES,
        failure_limit=FAILURE_LIMIT,
        verbose=True,
        client=None,
        backend="api",
        api_fallback=True,
        claude_bin=None,
        runner=None,
    ):
        self.model = model
        self.backend = backend if backend in BACKENDS else "api"
        self.api_fallback = api_fallback
        self._use_claude_code = self.backend == "claude-code"
        self._claude_bin = claude_bin
        self._runner = runner or subprocess.run
        self.effort = effort if effort in EFFORT_LEVELS else DEFAULT_EFFORT
        self.max_retries = max_retries
        self.failure_limit = failure_limit
        self.verbose = verbose
        self.cache_path = cache_path
        self._cache = cache if cache is not None else load_json(cache_path, {})
        self._cache_dirty = False
        self._client = client
        self._client_error = None
        self._failures = 0
        self.calls = 0
        self.cache_hits = 0
        # Billed usage this run. `tag` (e.g. the digest date) is stamped on each record.
        self.usage = {field: 0 for field in USAGE_FIELDS}
        self.cost_usd = 0.0
        self.usage_records = []
        self.tag = None

    # --- lifecycle ---------------------------------------------------------

    @property
    def client(self):
        if self._client is None and self._client_error is None:
            if not HAS_ANTHROPIC:
                self._client_error = "the anthropic package is not installed"
            else:
                try:
                    # Resolves ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN, or an
                    # `ant auth login` profile, in that order.
                    self._client = anthropic.Anthropic(max_retries=self.max_retries)
                except Exception as e:
                    self._client_error = str(e)
        return self._client

    @property
    def available(self):
        return self.client is not None and not self.tripped

    @property
    def tripped(self):
        return self._failures >= self.failure_limit

    def save_cache(self):
        if self._cache_dirty and self.cache_path is not None:
            write_json(self.cache_path, self._cache)
            self._cache_dirty = False

    def usage_summary(self):
        total_in = self.usage["input_tokens"] + self.usage["cache_read_input_tokens"] + self.usage["cache_creation_input_tokens"]
        priced = all(r["cost_usd"] is not None for r in self.usage_records) if self.usage_records else True
        cost = f"~${self.cost_usd:.2f}" if priced else f"~${self.cost_usd:.2f} (some calls unpriced)"
        return (
            f"{len(self.usage_records)} billed call(s) · {total_in:,} input / "
            f"{self.usage['output_tokens']:,} output tokens · {cost}"
        )

    def save_usage(self, path=USAGE_FILE):
        """Append this run's billed calls to the JSONL ledger and clear the buffer."""
        if not self.usage_records or path is None:
            return
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            for record in self.usage_records:
                handle.write(json.dumps(record) + "\n")
        self.usage_records = []

    # --- calls -------------------------------------------------------------

    def complete(self, prompt, system=None, max_tokens=DEFAULT_MAX_TOKENS, effort=None, schema=None, label=None):
        """Return the model's text, or a parsed object when `schema` is given.

        Returns None on any failure (missing package/key, refusal, tripped
        breaker, unparseable JSON) so callers can degrade rather than crash.
        `label` names the pass (triage, narrative, ...) in the usage ledger.
        """
        effort = effort if effort in EFFORT_LEVELS else self.effort
        key = self._cache_key(prompt, system, effort, schema)
        if key in self._cache:
            self.cache_hits += 1
            return self._cache[key].get("value")

        if self.tripped:
            self._log(f"skipping call: {self._failures} failures this run")
            return None

        response = None
        if self._use_claude_code:
            response = self._claude_code_call(prompt, system, effort, schema)
            if response is None:
                if not self.api_fallback:
                    self._failures += 1
                    return None
                # One failure usually means the CLI cannot answer at all (not
                # installed, logged out, plan limit), so stop paying its startup.
                self._use_claude_code = False
                self._log("falling back to the API for the rest of this run")

        if response is None:
            if self.client is None:
                self._log(f"skipping call: {self._client_error}")
                return None
            request = {
                "model": self.model,
                "max_tokens": max_tokens,
                "output_config": {"effort": effort},
                "messages": [{"role": "user", "content": prompt}],
            }
            if system:
                request["system"] = system
            if schema:
                request["output_config"]["format"] = {"type": "json_schema", "schema": schema}

            try:
                response = self.client.messages.create(**request)
            except Exception as e:
                self._failures += 1
                self._log(f"call failed ({type(e).__name__}): {e}")
                return None

        self.calls += 1
        # Record before any early return: a refusal or bad JSON is billed too.
        self._record_usage(response, label, effort)
        if getattr(response, "stop_reason", None) == "refusal":
            self._log("request was declined by safety classifiers")
            return None

        text = _first_text(response)
        if not text:
            self._log(f"empty response (stop_reason={getattr(response, 'stop_reason', None)})")
            return None

        value = text
        if schema:
            try:
                value = json.loads(text)
            except json.JSONDecodeError as e:
                self._failures += 1
                self._log(f"response was not valid JSON: {e}")
                return None

        self._failures = 0
        self._cache[key] = {"value": value, "model": self.model}
        self._cache_dirty = True
        return value

    # --- internals ---------------------------------------------------------

    def _claude_code_call(self, prompt, system, effort, schema):
        """One `claude -p` call shaped like an SDK response, or None on any failure."""
        claude_bin = self._claude_bin or find_claude_bin()
        if not claude_bin:
            self._log("Claude Code CLI not found")
            return None
        args = [claude_bin, "-p", "--model", self.model, "--effort", effort, "--output-format", "json"]
        if system:
            args += ["--system-prompt", system]
        if schema:
            args += ["--json-schema", json.dumps(schema)]
        args += CLAUDE_CODE_ISOLATION
        env = {k: v for k, v in os.environ.items() if k not in CLAUDE_CODE_STRIPPED_ENV}
        try:
            # An empty working folder, so no project CLAUDE.md is picked up.
            with tempfile.TemporaryDirectory() as workdir:
                proc = self._runner(
                    args, input=prompt, capture_output=True, text=True,
                    env=env, cwd=workdir, timeout=CLAUDE_CODE_TIMEOUT,
                )
        except Exception as e:
            self._log(f"Claude Code call failed ({type(e).__name__}): {e}")
            return None
        if proc.returncode != 0:
            self._log(f"Claude Code exited {proc.returncode}: {(proc.stderr or proc.stdout or '').strip()[:300]}")
            return None
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            self._log(f"Claude Code output was not JSON: {e}")
            return None
        if payload.get("is_error"):
            self._log(f"Claude Code returned an error ({payload.get('subtype')}): {str(payload.get('result'))[:300]}")
            return None

        if schema and payload.get("structured_output") is not None:
            text = json.dumps(payload["structured_output"])
        else:
            text = payload.get("result") or ""
        usage = payload.get("usage") or {}
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)] if text else [],
            stop_reason="end_turn",
            usage=SimpleNamespace(**{field: usage.get(field, 0) for field in USAGE_FIELDS}),
            backend="claude-code",
        )

    def _record_usage(self, response, label, effort):
        raw = getattr(response, "usage", None)
        if raw is None:
            return
        usage = {field: int(getattr(raw, field, 0) or 0) for field in USAGE_FIELDS}
        cost = estimate_cost(self.model, usage)
        for field, value in usage.items():
            self.usage[field] += value
        self.cost_usd += cost or 0.0
        self.usage_records.append({
            "at": datetime.datetime.now().isoformat(timespec="seconds"),
            "tag": self.tag,
            "label": label,
            "backend": getattr(response, "backend", "api"),
            "model": self.model,
            "effort": effort,
            "stop_reason": getattr(response, "stop_reason", None),
            **usage,
            "cost_usd": round(cost, 6) if cost is not None else None,
        })

    def _cache_key(self, prompt, system, effort, schema):
        payload = json.dumps(
            {
                "version": COMPREHENSION_CACHE_VERSION,
                "model": self.model,
                "effort": effort,
                "system": system or "",
                "prompt": prompt,
                "schema": schema,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _log(self, message):
        if self.verbose:
            print(f"  [Comprehension/{self.model}] {message}")


def _first_text(response):
    for block in getattr(response, "content", None) or []:
        if getattr(block, "type", None) == "text":
            return (getattr(block, "text", "") or "").strip()
    return ""
