"""One background collection at a time for the local API process."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Event

from fastapi.concurrency import run_in_threadpool

from packages.collectors.signalmap_collectors.automotive_live import (
    collect_automotive_universe,
)


class CollectionJobs:
    def __init__(self, database: Path, graph_path: Path) -> None:
        self.database = database
        self.graph_path = graph_path
        self.task: asyncio.Task | None = None
        self.stop = Event()
        self.state: dict = {"status": "idle", "completed": 0, "total": 0}
        self.queue: list[str | None] = []
        # Companies someone asked for (Analyse company) whose collection has not finished yet.
        self.requested: set[str] = set()
        # Which sources were checked for each company in its latest collection.
        self.coverage_path = database.with_name(f"{database.stem}-coverage.json")

    def label(self, company_id: str) -> str | None:
        """"Waiting to collect", "Collecting now (x of y checks)" or None for this company."""
        if company_id in self.queue:
            return "Waiting to collect"
        if not self.collecting(company_id):
            return None
        if self.state.get("currentCompany") == company_id:
            return f"Collecting now ({self.state.get('completed', 0)} of {self.state.get('total') or '?'} checks)"
        return "Waiting to collect"

    def collecting(self, company_id: str) -> bool:
        """True while a running or waiting collection includes this company."""
        if company_id in self.queue or (None in self.queue and company_id):
            return True
        return (
            self.state.get("status") == "running"
            and self.state.get("companyId") in (None, company_id)
            and company_id not in self.state.get("finishedCompanies", [])
        )

    def coverage(self, company_id: str) -> dict | None:
        try:
            return json.loads(self.coverage_path.read_text()).get(company_id)
        except (OSError, ValueError):
            return None

    def _progress(self, progress: dict) -> None:
        progress = dict(progress)
        # The job's own companyId says which companies it covers; the progress names the one being checked.
        if "companyId" in progress:
            progress["currentCompany"] = progress.pop("companyId")
        finished = progress.pop("finishedCompany", None)
        company_results = progress.pop("companyResults", None)
        self.state.update(progress)
        if finished:
            self.state["finishedCompanies"] = [*self.state.get("finishedCompanies", []), finished]
            self._save_coverage({"results": company_results or []})
            self.requested.discard(finished)

    def progress_note(self, company_id: str) -> str:
        """The provisional line for a report written while this company is still being collected."""
        if company_id in self.queue:
            return "Provisional: this company is waiting for its collection to start; the report uses the records collected before."
        if not self.collecting(company_id):
            return ""
        return f"Provisional: collection still running ({self.state.get('completed', 0)} of {self.state.get('total') or '?'} checks); the report uses the records collected so far."

    def _save_coverage(self, result: dict) -> None:
        try:
            saved = json.loads(self.coverage_path.read_text())
        except (OSError, ValueError):
            saved = {}
        checked_at = datetime.now(timezone.utc).isoformat()
        by_company: dict[str, list] = {}
        for item in [*result.get("results", []), *result.get("notCovered", [])]:
            if item.get("companyId"):
                by_company.setdefault(item["companyId"], []).append(
                    {key: item[key] for key in ("sourceId", "status", "fetched", "new", "error", "reason") if key in item}
                )
        for company_id, sources in by_company.items():
            saved[company_id] = {"checkedAt": checked_at, "sources": sources}
        try:
            self.coverage_path.write_text(json.dumps(saved, indent=2))
        except OSError:
            pass

    def start(self, company_id: str | None = None) -> dict:
        # Called on the event loop: checking and scheduling have no await gap.
        if company_id:
            self.requested.add(company_id)
        if self.task is not None and not self.task.done():
            # A company added while another collection runs is collected straight after it.
            if not self.collecting(company_id or "") and company_id not in self.queue:
                self.queue.append(company_id)
            return {**self.state, "queued": list(self.queue)}
        self._begin(company_id)
        return dict(self.state)

    def _begin(self, company_id: str | None) -> None:
        self.stop.clear()
        self.state = {
            "status": "running", "completed": 0, "total": 0,
            "companyId": company_id,
            "startedAt": datetime.now(timezone.utc).isoformat(),
        }
        self.task = asyncio.create_task(self._run(company_id))

    async def _run(self, company_id: str | None) -> None:
        loop = asyncio.get_running_loop()
        try:
            result = await run_in_threadpool(
                collect_automotive_universe,
                self.database,
                graph_path=self.graph_path,
                company_ids=[company_id] if company_id else None,
                on_progress=lambda progress: loop.call_soon_threadsafe(self._progress, progress),
                stop=self.stop,
            )
            self._save_coverage(result)
            self.state.update(
                status="stopped" if self.stop.is_set() else result["status"],
                finishedAt=datetime.now(timezone.utc).isoformat(),
                completed=len(result["results"]),
                result=result,
            )
        except Exception as error:  # noqa: BLE001 - expose failure and allow retry
            self.state.update(status="failed", error=str(error))
        if company_id is None:
            self.requested = {item for item in self.requested if item in self.queue}
        else:
            self.requested.discard(company_id)
        if self.queue and not self.stop.is_set():
            self._begin(self.queue.pop(0))

    async def close(self) -> None:
        self.stop.set()
        if self.task is not None:
            await self.task
