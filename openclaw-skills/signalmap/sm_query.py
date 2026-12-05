"""Small read-only client for the SignalMap investigation API."""

from __future__ import annotations

import os
from typing import Any, Self

import httpx

DEFAULT_BASE_URL = os.environ.get("SIGNALMAP_URL", "http://127.0.0.1:8000")


class SignalMapClient:
    """Read-only access to company investigations and their evidence trail."""

    def __init__(self, base_url: str = DEFAULT_BASE_URL, *, timeout: float = 15.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout)
        return self._client

    async def _get(self, path: str) -> dict[str, Any]:
        response = await self._http().get(path)
        response.raise_for_status()
        return response.json()

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def health(self) -> dict[str, Any]:
        return await self._get("/health")

    async def companies(self) -> list[dict[str, Any]]:
        return (await self._get("/snapshot/companies"))["companies"]

    async def discoveries(self) -> dict[str, Any]:
        """Return ranked cross-company discovery output and universe metadata."""
        return await self._get("/snapshot/discoveries")

    async def investigation(self, company_id: str) -> dict[str, Any]:
        if not company_id or "/" in company_id or ".." in company_id:
            raise ValueError("company_id must be a single non-empty path segment")
        return await self._get(f"/snapshot/companies/{company_id}/investigation")

    async def sources(self) -> list[dict[str, Any]]:
        return (await self._get("/snapshot/sources"))["sources"]

    async def observed_evidence(self, company_id: str) -> list[dict[str, Any]]:
        investigation = await self.investigation(company_id)
        return [
            event
            for event in investigation["events"]
            if event.get("analysis", {}).get("classification") == "observed"
        ]
