"""Check that SignalMap can reach the local Qwen model, using the same settings as the API."""

from __future__ import annotations

import os
import sys
import time

from packages.reporting.reporting.llm import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    complete_from_env,
)


def main() -> int:
    base_url = os.environ.get("SIGNALMAP_LLM_BASE_URL") or DEFAULT_BASE_URL
    model = os.environ.get("SIGNALMAP_LLM_MODEL") or DEFAULT_MODEL
    print(f"Server: {base_url}")
    print(f"Model:  {model}")
    complete = complete_from_env()
    if complete is None:
        print("SIGNALMAP_LLM is off, so reports use the fixed-rule text. Unset it to use the model.")
        return 1
    started = time.monotonic()
    try:
        answer = complete("Describe this public record in one sentence: [1] source: FCC equipment authorization; title: Radio module grant.")
    except Exception as error:  # noqa: BLE001 - show any failure to the person running the check
        print(f"FAILED: {error}")
        print("Is Ollama running, and has the model been pulled? Try: ollama pull " + model)
        return 1
    print(f"OK in {time.monotonic() - started:.1f}s: {answer}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
