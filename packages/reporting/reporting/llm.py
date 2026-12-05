"""Local language-model client for report text (Qwen through an OpenAI-compatible API).

SignalMap runs Qwen on the user's own machine through Ollama, llama.cpp's
``llama-server`` or LM Studio. All three serve the OpenAI chat-completions
API on localhost, so one small HTTP client covers them and no provider SDK
is needed. The default model, ``qwen2.5:14b-instruct-q6_K`` (6-bit), uses
about 13 to 14 GB of VRAM, so it runs fully on a 16 GB laptop GPU such as the
RTX 4090 Laptop with 2 to 3 GB to spare; use ``qwen2.5:7b`` on an 8 GB card.

When the server is not running, the first call fails fast and every report
uses the rule writer until the server comes back. Tests set
``SIGNALMAP_LLM=off`` or pass a fake ``post`` function, so no test ever
calls a model.

Environment:
- ``SIGNALMAP_LLM``: set to ``off`` to always use the rule writer.
- ``SIGNALMAP_LLM_BASE_URL``: default ``http://localhost:11434/v1`` (Ollama).
- ``SIGNALMAP_LLM_MODEL``: default ``qwen2.5:14b-instruct-q6_K``.
- ``SIGNALMAP_LLM_API_KEY``: only for servers that require one.
- ``SIGNALMAP_LLM_TIMEOUT``: seconds per request, default 120.
- ``SIGNALMAP_LLM_MAX_CALLS``: cap on model calls per process, default 5000.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections.abc import Callable, Mapping
from typing import Any
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import ProxyHandler, Request, build_opener

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "qwen2.5:14b-instruct-q6_K"
RETRY_AFTER_SECONDS = 60.0

SYSTEM_PROMPT = (
    "You write short, neutral text for SignalMap, a tool that estimates what a company may be "
    "preparing from public records. Use only the facts you are given, cite record numbers in "
    "square brackets when asked, never present an estimate as a confirmed plan, never give "
    "investment, legal or financial advice, and never name individual people. Reply in English "
    "with the requested text only."
)

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# A system proxy must never see requests to the model on this machine.
DIRECT = build_opener(ProxyHandler({}))
THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)

Post = Callable[[str, Mapping[str, Any], Mapping[str, str], float], Mapping[str, Any]]


class ModelUnavailableError(RuntimeError):
    """The local model server could not be reached; the caller falls back to rules."""


def http_post_json(url: str, payload: Mapping[str, Any], headers: Mapping[str, str], timeout: float) -> Mapping[str, Any]:
    request = Request(url, data=json.dumps(payload).encode(), headers={**headers, "Content-Type": "application/json"}, method="POST")
    opener = DIRECT if urlparse(url).hostname in LOCAL_HOSTS else build_opener()
    try:
        with opener.open(request, timeout=timeout) as response:
            return json.loads(response.read())
    except (URLError, TimeoutError, ConnectionError) as error:
        raise ModelUnavailableError(f"language model server not reachable at {url}: {error}") from error


def openai_compatible_complete(
    *,
    base_url: str = DEFAULT_BASE_URL,
    model: str = DEFAULT_MODEL,
    api_key: str = "",
    timeout: float = 120.0,
    post: Post = http_post_json,
) -> Callable[[str], str]:
    """Return a prompt -> text function backed by a chat-completions endpoint."""
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    def complete(prompt: str) -> str:
        response = post(
            url,
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 900,
                "stream": False,
            },
            headers,
            timeout,
        )
        choices = response.get("choices") or []
        if not choices:
            raise RuntimeError("language model returned no choices")
        text = str((choices[0].get("message") or {}).get("content") or "")
        # Qwen3 models may include their reasoning; only the answer is kept.
        return THINKING.sub("", text).strip()

    return complete


def fail_fast(
    complete: Callable[[str], str],
    *,
    retry_after: float = RETRY_AFTER_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> Callable[[str], str]:
    """After the server is unreachable once, skip calls for ``retry_after`` seconds.

    A report can ask for dozens of descriptions; without this each would wait
    for its own connection error.
    """
    down_until = 0.0

    def wrapped(prompt: str) -> str:
        nonlocal down_until
        if clock() < down_until:
            raise ModelUnavailableError("language model server was unreachable a moment ago")
        try:
            return complete(prompt)
        except ModelUnavailableError:
            down_until = clock() + retry_after
            raise

    return wrapped


def cached_and_capped(complete: Callable[[str], str], *, max_calls: int) -> Callable[[str], str]:
    """Reuse answers for identical prompts and stop calling the model after ``max_calls``."""
    cache: dict[str, str] = {}
    calls = 0

    def wrapped(prompt: str) -> str:
        nonlocal calls
        key = hashlib.sha256(prompt.encode()).hexdigest()
        if key in cache:
            return cache[key]
        if calls >= max_calls:
            raise RuntimeError("language model usage cap reached")
        answer = complete(prompt)
        calls += 1
        cache[key] = answer
        return answer

    return wrapped


def complete_from_env(environ: Mapping[str, str] = os.environ, *, post: Post = http_post_json) -> Callable[[str], str] | None:
    """Build the configured local model client, or None when it is switched off."""
    if str(environ.get("SIGNALMAP_LLM", "")).lower() in {"0", "off", "false", "no", "rules"}:
        return None
    complete = openai_compatible_complete(
        base_url=str(environ.get("SIGNALMAP_LLM_BASE_URL") or DEFAULT_BASE_URL),
        model=str(environ.get("SIGNALMAP_LLM_MODEL") or DEFAULT_MODEL),
        api_key=str(environ.get("SIGNALMAP_LLM_API_KEY") or ""),
        timeout=float(environ.get("SIGNALMAP_LLM_TIMEOUT") or 120),
        post=post,
    )
    max_calls = int(environ.get("SIGNALMAP_LLM_MAX_CALLS") or 5000)
    # Failures are not cached, so a server started later is picked up.
    return cached_and_capped(fail_fast(complete), max_calls=max_calls)
