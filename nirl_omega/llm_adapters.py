"""NIRL Omega: LLM provider adapters with honest NOT_RUN semantics.

Providers: OpenAI, Anthropic, Gemini, DeepSeek, OpenAI-compatible (generic),
Ollama, vLLM, custom local (llama.cpp subprocess, allowlisted binary only).

Rules enforced in code:
- API keys come ONLY from environment variables. They are never hardcoded,
  never logged, and never appear in repr()/str()/result dicts (redacted).
- No key / no reachable local server -> status NOT_RUN with a reason.
  Nothing is fabricated: no fake completions, no fake usage numbers.
- Every call records provenance: provider, model id + version string as
  configured/returned, routing decision, latency, token usage and cost
  estimate (only when the provider/registry supplies prices).
- Structured output is validated against a small JSON-schema subset
  (type/required/properties/items/enum) before being accepted.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request

REDACTED = "***redacted***"


# ---------------------------------------------------------------- registry
# Prices are USD per 1M tokens as published by providers at registry-write
# time; they are estimates for budgeting, labelled as such in every record.
# Unknown price -> None -> cost reported as None, never invented.
MODEL_REGISTRY: dict[str, dict] = {
    "openai": {
        "env_key": "OPENAI_API_KEY", "base_url": "https://api.openai.com/v1",
        "kind": "openai_compatible",
        "models": {"gpt-4o-mini": {"input_per_1m": 0.15, "output_per_1m": 0.60}},
    },
    "anthropic": {
        "env_key": "ANTHROPIC_API_KEY", "base_url": "https://api.anthropic.com/v1",
        "kind": "anthropic",
        "models": {"claude-3-5-haiku-latest": {"input_per_1m": 0.80, "output_per_1m": 4.00}},
    },
    "gemini": {
        "env_key": "GEMINI_API_KEY", "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "kind": "gemini",
        "models": {"gemini-2.0-flash": {"input_per_1m": 0.10, "output_per_1m": 0.40}},
    },
    "deepseek": {
        "env_key": "DEEPSEEK_API_KEY", "base_url": "https://api.deepseek.com/v1",
        "kind": "openai_compatible",
        "models": {"deepseek-chat": {"input_per_1m": 0.27, "output_per_1m": 1.10}},
    },
    "openai_compatible": {   # any OpenAI-shaped endpoint; base URL from env
        "env_key": "OPENAI_COMPATIBLE_API_KEY", "env_base_url": "OPENAI_COMPATIBLE_BASE_URL",
        "base_url": None, "kind": "openai_compatible", "models": {},
    },
    "ollama": {              # local server, no key
        "env_key": None, "env_base_url": "OLLAMA_BASE_URL",
        "base_url": "http://127.0.0.1:11434", "kind": "ollama", "models": {},
    },
    "vllm": {                # local/self-hosted, OpenAI-shaped, key optional
        "env_key": "VLLM_API_KEY", "env_base_url": "VLLM_BASE_URL",
        "base_url": "http://127.0.0.1:8000/v1", "kind": "openai_compatible",
        "key_optional": True, "models": {},
    },
    "llama_cpp": {           # custom local via allowlisted subprocess binary
        "env_key": None, "kind": "llama_cpp", "models": {},
        "env_binary": "NIRL_LLAMA_CPP_BIN", "env_model": "NIRL_LLAMA_CPP_MODEL",
    },
}

# Only these binary basenames may ever be executed for the local adapter.
LLAMA_CPP_ALLOWLIST = frozenset({"llama-cli", "llama-completion", "llama"})


class AdapterError(Exception):
    pass


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _http_json(url: str, payload: dict, headers: dict, timeout: float) -> dict:
    if not (url.startswith(("https://", "http://127.0.0.1", "http://localhost"))):
        raise ValueError("only https or loopback http URLs allowed")
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - scheme/host guard above
        return json.loads(resp.read().decode("utf-8", "replace"))


# ------------------------------------------------------- structured output
def validate_structured(value, schema: dict, path: str = "$") -> list[str]:
    """Small JSON-schema subset validator. Returns list of errors (empty=ok)."""
    errors: list[str] = []
    t = schema.get("type")
    py: dict[str, type | tuple[type, ...]] = {"object": dict, "array": list, "string": str, "number": (int, float),
          "integer": int, "boolean": bool}
    if t in py:
        if t == "boolean" and not isinstance(value, bool):
            errors.append(f"{path}: expected boolean")
        elif t == "integer" and (not isinstance(value, int) or isinstance(value, bool)):
            errors.append(f"{path}: expected integer")
        elif t not in ("boolean", "integer") and not isinstance(value, py[t]):
            errors.append(f"{path}: expected {t}, got {type(value).__name__}")
            return errors
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in enum {schema['enum']}")
    if t == "object" and isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required {req!r}")
        for k, sub in schema.get("properties", {}).items():
            if k in value:
                errors += validate_structured(value[k], sub, f"{path}.{k}")
    if t == "array" and isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            errors += validate_structured(item, schema["items"], f"{path}[{i}]")
    return errors


# ---------------------------------------------------------------- adapter
class LLMAdapter:
    """One provider. Key is read from env at call time, held only in a
    private attribute, redacted from repr and from every returned record."""

    def __init__(self, provider: str, model: str | None = None,
                 timeout_s: float = 30.0, max_retries: int = 2,
                 environ: dict | None = None):
        if provider not in MODEL_REGISTRY:
            raise AdapterError(f"unknown provider {provider!r}; "
                               f"known: {sorted(MODEL_REGISTRY)}")
        self.provider = provider
        self.spec = MODEL_REGISTRY[provider]
        models = self.spec.get("models") or {}
        self.model = model or (next(iter(models)) if models else None)
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self._env = os.environ if environ is None else environ
        self.usage_log: list[dict] = []

    # key isolation -------------------------------------------------------
    @property
    def _api_key(self) -> str | None:
        env_key = self.spec.get("env_key")
        return self._env.get(env_key) if env_key else None

    def __repr__(self) -> str:
        return (f"LLMAdapter(provider={self.provider!r}, model={self.model!r}, "
                f"api_key={REDACTED if self._api_key else None})")

    __str__ = __repr__

    def _base_url(self) -> str | None:
        env_base = self.spec.get("env_base_url")
        if env_base and self._env.get(env_base):
            return self._env[env_base].rstrip("/")
        return self.spec.get("base_url")

    def _not_run(self, reason: str) -> dict:
        rec = {"status": "NOT_RUN", "provider": self.provider,
               "model": self.model, "reason": reason, "ts": _now(),
               "text": None, "usage": None, "cost_usd_estimate": None}
        self.usage_log.append(rec)
        return rec

    def availability(self) -> dict:
        """Honest preflight: would a call even be attempted?"""
        kind = self.spec["kind"]
        if kind == "llama_cpp":
            binary, model = (self._env.get(self.spec["env_binary"]),
                             self._env.get(self.spec["env_model"]))
            if not binary or not model:
                return {"status": "NOT_RUN",
                        "reason": "NIRL_LLAMA_CPP_BIN / NIRL_LLAMA_CPP_MODEL not set"}
            if os.path.basename(binary) not in LLAMA_CPP_ALLOWLIST:
                return {"status": "NOT_RUN",
                        "reason": f"binary {os.path.basename(binary)!r} not in allowlist"}
            if not (os.path.isfile(binary) and os.path.isfile(model)):
                return {"status": "NOT_RUN", "reason": "binary or model file missing"}
            return {"status": "READY", "reason": "allowlisted binary + model present"}
        if self.spec.get("env_key") and not self.spec.get("key_optional") \
                and not self._api_key:
            return {"status": "NOT_RUN",
                    "reason": f"{self.spec['env_key']} not set in environment"}
        if not self._base_url():
            return {"status": "NOT_RUN",
                    "reason": f"{self.spec.get('env_base_url')} not set in environment"}
        if not self.model:
            return {"status": "NOT_RUN", "reason": "no model configured"}
        return {"status": "READY", "reason": "key/base-url/model configured"}

    # call ----------------------------------------------------------------
    def complete(self, prompt: str, schema: dict | None = None,
                 max_tokens: int = 512) -> dict:
        avail = self.availability()
        if avail["status"] != "READY":
            return self._not_run(avail["reason"])
        started = time.time()
        last_err = None
        for attempt in range(self.max_retries + 1):
            try:
                text, usage, model_version = self._dispatch(prompt, max_tokens)
                break
            except Exception as e:  # noqa: BLE001 - reported, never hidden
                last_err = e
                retryable = isinstance(e, (urllib.error.URLError, TimeoutError)) \
                    or (isinstance(e, urllib.error.HTTPError) and e.code in (429, 500, 502, 503))
                if not retryable or attempt == self.max_retries:
                    # NOTE: error text only; headers/keys are never included.
                    return self._not_run(f"{type(e).__name__}: {e}")
                time.sleep(min(0.5 * (attempt + 1), 2.0))
        else:  # pragma: no cover
            return self._not_run(f"exhausted retries: {last_err}")

        rec = {"status": "PASS", "provider": self.provider, "model": self.model,
               "model_version_provenance": model_version or self.model,
               "ts": _now(), "latency_s": round(time.time() - started, 3),
               "text": text, "usage": usage,
               "cost_usd_estimate": self._cost(usage)}
        if schema is not None:
            try:
                parsed = json.loads(text)
            except Exception:  # noqa: BLE001 - deliberate boundary, failure recorded not hidden
                rec.update(status="INVALID_OUTPUT",
                           validation_errors=["response is not valid JSON"])
            else:
                errors = validate_structured(parsed, schema)
                rec["structured"] = parsed
                rec["validation_errors"] = errors
                if errors:
                    rec["status"] = "INVALID_OUTPUT"
        self.usage_log.append({k: v for k, v in rec.items() if k != "text"})
        return rec

    def _cost(self, usage: dict | None) -> float | None:
        price = (self.spec.get("models") or {}).get(self.model or "")
        if not price or not usage or usage.get("input_tokens") is None \
                or usage.get("output_tokens") is None:
            return None     # unknown price/usage -> None, never invented
        return round((usage.get("input_tokens", 0) * price["input_per_1m"]
                      + usage.get("output_tokens", 0) * price["output_per_1m"]) / 1e6, 6)

    def _dispatch(self, prompt: str, max_tokens: int):
        kind = self.spec["kind"]
        base, key = self._base_url(), self._api_key
        if kind == "openai_compatible":
            headers = {"Authorization": f"Bearer {key}"} if key else {}
            data = _http_json(f"{base}/chat/completions",
                              {"model": self.model, "max_tokens": max_tokens,
                               "messages": [{"role": "user", "content": prompt}]},
                              headers, self.timeout_s)
            u = data.get("usage") or {}
            return (data["choices"][0]["message"]["content"],
                    {"input_tokens": u.get("prompt_tokens"),
                     "output_tokens": u.get("completion_tokens")},
                    data.get("model"))
        if kind == "anthropic":
            data = _http_json(f"{base}/messages",
                              {"model": self.model, "max_tokens": max_tokens,
                               "messages": [{"role": "user", "content": prompt}]},
                              {"x-api-key": key, "anthropic-version": "2023-06-01"},
                              self.timeout_s)
            u = data.get("usage") or {}
            text = "".join(b.get("text", "") for b in data.get("content", [])
                           if b.get("type") == "text")
            return text, {"input_tokens": u.get("input_tokens"),
                          "output_tokens": u.get("output_tokens")}, data.get("model")
        if kind == "gemini":
            # Key goes in a header, never in the URL (URLs get logged).
            data = _http_json(
                f"{base}/models/{self.model}:generateContent",
                {"contents": [{"parts": [{"text": prompt}]}],
                 "generationConfig": {"maxOutputTokens": max_tokens}},
                {"x-goog-api-key": key}, self.timeout_s)
            u = data.get("usageMetadata") or {}
            text = "".join(p.get("text", "") for p in
                           data["candidates"][0]["content"]["parts"])
            return text, {"input_tokens": u.get("promptTokenCount"),
                          "output_tokens": u.get("candidatesTokenCount")}, \
                data.get("modelVersion") or self.model
        if kind == "ollama":
            data = _http_json(f"{base}/api/generate",
                              {"model": self.model, "prompt": prompt, "stream": False},
                              {}, self.timeout_s)
            return data.get("response", ""), \
                {"input_tokens": data.get("prompt_eval_count"),
                 "output_tokens": data.get("eval_count")}, data.get("model")
        if kind == "llama_cpp":
            binary = self._env[self.spec["env_binary"]]
            model_path = self._env[self.spec["env_model"]]
            proc = subprocess.run(   # argv list, no shell, allowlisted binary
                [binary, "-m", model_path, "-p", prompt,
                 "-n", str(max_tokens), "--temp", "0", "--no-display-prompt"],
                check=False, capture_output=True, text=True, timeout=self.timeout_s)
            if proc.returncode != 0:
                raise AdapterError(
                    f"llama.cpp exited {proc.returncode}: {proc.stderr[-300:]}")
            return proc.stdout.strip(), None, os.path.basename(model_path)
        raise AdapterError(f"unhandled provider kind {kind!r}")  # pragma: no cover


# ---------------------------------------------------------------- routing
class Router:
    """Routing config: ordered provider preference; first READY wins.
    If none is ready the result is NOT_RUN listing every reason."""

    def __init__(self, routes: list[dict], environ: dict | None = None):
        """routes: [{"provider": ..., "model": ...}, ...] in preference order."""
        self.adapters = [LLMAdapter(r["provider"], r.get("model"),
                                    environ=environ) for r in routes]

    def complete(self, prompt: str, **kw) -> dict:
        reasons = []
        for adapter in self.adapters:
            avail = adapter.availability()
            if avail["status"] != "READY":
                reasons.append(f"{adapter.provider}: {avail['reason']}")
                continue
            rec = adapter.complete(prompt, **kw)
            rec["routing"] = {"chosen": adapter.provider, "skipped": reasons}
            return rec
        return {"status": "NOT_RUN", "provider": None, "model": None,
                "reason": "no provider available", "routing": {"skipped": reasons},
                "text": None, "usage": None, "cost_usd_estimate": None, "ts": _now()}

    def usage_summary(self) -> dict:
        calls = [r for a in self.adapters for r in a.usage_log]
        costs = [r["cost_usd_estimate"] for r in calls
                 if r.get("cost_usd_estimate") is not None]
        return {"calls": len(calls),
                "pass": sum(1 for r in calls if r["status"] == "PASS"),
                "not_run": sum(1 for r in calls if r["status"] == "NOT_RUN"),
                "cost_usd_estimate_total": round(sum(costs), 6) if costs else None}
