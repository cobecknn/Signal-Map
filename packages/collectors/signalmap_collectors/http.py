"""Small HTTP boundary used by live spikes, kept injectable for tests."""

from __future__ import annotations

import json
import time
from collections.abc import Mapping
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen


class JsonHttpClient:
    def __init__(
        self,
        *,
        timeout: float = 15,
        user_agent: str = "SignalMap/0.1 contact: signalmap@example.invalid",
        retries: int = 3,
        max_response_bytes: int = 10_000_000,
    ) -> None:
        self.timeout = timeout
        self.user_agent = user_agent
        self.retries = retries
        self.max_response_bytes = max_response_bytes

    def get_json(self, url: str, *, headers: Mapping[str, str] | None = None) -> Any:
        request_headers = {"Accept": "application/json", "User-Agent": self.user_agent}
        request_headers.update(headers or {})
        return json.loads(self._get_bytes(url, request_headers))

    def get_text(self, url: str, *, headers: Mapping[str, str] | None = None) -> str:
        request_headers = {"Accept": "text/plain", "User-Agent": self.user_agent}
        request_headers.update(headers or {})
        return self._get_bytes(url, request_headers).decode("utf-8")

    def _get_bytes(self, url: str, request_headers: Mapping[str, str]) -> bytes:
        request = Request(url, headers=request_headers)
        for attempt in range(self.retries + 1):
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    content = response.read(self.max_response_bytes + 1)
                    if len(content) > self.max_response_bytes:
                        raise ValueError("response is larger than the configured limit")
                    return content
            except HTTPError as error:
                if (
                    error.code not in {429, 500, 502, 503, 504}
                    or attempt >= self.retries
                ):
                    raise
                retry_after = error.headers.get("Retry-After")
                delay = (
                    float(retry_after)
                    if retry_after and retry_after.isdigit()
                    else 2**attempt
                )
                time.sleep(min(delay, 60))
        raise RuntimeError("HTTP retry loop ended unexpectedly")
