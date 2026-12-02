# Thin clients for the model backends. Stdlib urllib only, so the whole tool
# has one dependency (PyYAML). Every provider returns the same Reply shape.
from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import dataclass


@dataclass
class Reply:
    text: str
    latency_ms: int
    input_tokens: int = 0
    output_tokens: int = 0
    error: str = ""


def _post(url: str, body: dict, headers: dict, timeout: int) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _timed(fn):
    def wrap(*a, **kw) -> Reply:
        t0 = time.perf_counter()
        try:
            reply = fn(*a, **kw)
        except Exception as e:  # network errors, bad keys, timeouts: record it, keep the run going
            return Reply("", int((time.perf_counter() - t0) * 1000), error=f"{type(e).__name__}: {e}")
        if not reply.latency_ms:  # mock replies can carry a simulated latency
            reply.latency_ms = int((time.perf_counter() - t0) * 1000)
        return reply
    return wrap


@_timed
def ollama(model: str, system: str, prompt: str, cfg: dict) -> Reply:
    host = cfg.get("host", os.environ.get("OLLAMA_HOST", "http://localhost:11434"))
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    r = _post(f"{host}/api/chat", {"model": model, "messages": msgs, "stream": False,
                                   "options": {"temperature": cfg.get("temperature", 0)}}, {}, cfg.get("timeout", 120))
    return Reply(r["message"]["content"], 0, r.get("prompt_eval_count", 0), r.get("eval_count", 0))


@_timed
def anthropic(model: str, system: str, prompt: str, cfg: dict) -> Reply:
    key = os.environ["ANTHROPIC_API_KEY"]
    body = {"model": model, "max_tokens": cfg.get("max_tokens", 1024), "temperature": cfg.get("temperature", 0),
            "messages": [{"role": "user", "content": prompt}]}
    if system:
        body["system"] = system
    r = _post("https://api.anthropic.com/v1/messages", body,
              {"x-api-key": key, "anthropic-version": "2023-06-01"}, cfg.get("timeout", 120))
    text = "".join(b.get("text", "") for b in r["content"] if b["type"] == "text")
    return Reply(text, 0, r["usage"]["input_tokens"], r["usage"]["output_tokens"])


@_timed
def openai_compat(model: str, system: str, prompt: str, cfg: dict) -> Reply:
    # Anything that speaks the /chat/completions shape: OpenAI, vLLM, LM Studio, llama.cpp server...
    base = cfg.get("base_url", "https://api.openai.com/v1")
    key = os.environ.get(cfg.get("api_key_env", "OPENAI_API_KEY"), "")
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    r = _post(f"{base}/chat/completions", {"model": model, "messages": msgs, "temperature": cfg.get("temperature", 0)},
              {"authorization": f"Bearer {key}"} if key else {}, cfg.get("timeout", 120))
    u = r.get("usage", {})
    return Reply(r["choices"][0]["message"]["content"], 0, u.get("prompt_tokens", 0), u.get("completion_tokens", 0))


@_timed
def mock(model: str, system: str, prompt: str, cfg: dict) -> Reply:
    # Canned answers from a YAML file (one per mock model), keyed by case id. Used by the
    # tests and the demo so they run without a GPU or an API key.
    a = cfg["answers"].get(cfg["_case_id"], "")
    text, ms = (a["text"], a.get("latency_ms", 0)) if isinstance(a, dict) else (a, 0)
    return Reply(text, ms, len(prompt) // 4, len(text) // 4)


PROVIDERS = {"ollama": ollama, "anthropic": anthropic, "openai": openai_compat, "mock": mock}
