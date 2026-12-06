"""Broad query planning, date partitioning, and explicit coverage receipts."""

from __future__ import annotations

import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlencode

from .common import BudgetExhausted, ResearchError, repo_name, utc_now

DEFAULT_BANDS = ("0", "1..20", "21..200", ">200")


def expand_query(raw: str, bands: list[str] | None) -> list[dict[str, str]]:
    query = raw.strip()
    if not query or len(query) > 1000 or "\n" in query or "\r" in query:
        raise ResearchError("Queries must be nonempty, single-line strings under 1000 characters.")
    if re.search(r"\bcreated:", query):
        raise ResearchError(
            "Use --since/--until instead of a created: qualifier so partitioning stays unambiguous."
        )
    if not re.search(r"\bin:", query):
        query += " in:name,description,readme"
    if not re.search(r"\bfork:", query):
        query += " fork:false"
    query += " is:public"
    chosen = [""] if re.search(r"\bstars:", query) else (bands or list(DEFAULT_BANDS))
    result = []
    for band in chosen:
        if band and not re.fullmatch(r"(?:[<>]=?)?\d+|\d+\.\.\d+", band):
            raise ResearchError("Invalid star band; use 0, 1..20, or >200.")
        result.append(
            {
                "query": query + (f" stars:{band}" if band else ""),
                "star_band": band or "explicit",
                "original": raw,
            }
        )
    return result


def query_plan(queries: list[str], bands: list[str] | None = None) -> list[dict[str, str]]:
    plan: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in queries:
        for item in expand_query(raw, bands):
            if item["query"] not in seen:
                seen.add(item["query"])
                plan.append(item)
    # All semantic queries get their low-star probe before higher-star bands.
    band_order = {band: index for index, band in enumerate(bands or DEFAULT_BANDS)}
    plan.sort(key=lambda item: band_order.get(item["star_band"], 0))
    for index, item in enumerate(plan, 1):
        item["id"] = f"q{index}"
    return plan


def normalize_candidate(item: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ResearchError("Malformed repository result.")
    if item.get("private") is not False:
        raise ResearchError("A non-public or unverified-visibility result was omitted.")
    name = repo_name(item["full_name"])
    identifier = item["id"]
    if not isinstance(identifier, int) or isinstance(identifier, bool) or identifier <= 0:
        raise ResearchError("Repository has no valid numeric identity.")
    stars = item.get("stargazers_count")
    if not isinstance(stars, int) or isinstance(stars, bool) or stars < 0:
        raise ResearchError("Repository star metadata is malformed.")
    license_data = item.get("license")
    return {
        "id": identifier,
        "full_name": name,
        "url": "https://github.com/" + name,
        "description": str(item.get("description") or "")[:4000],
        "stars": stars,
        "language": item.get("language"),
        "topics": item.get("topics") or [],
        "license": license_data.get("spdx_id") if isinstance(license_data, dict) else None,
        "created_at": item.get("created_at"),
        "pushed_at": item.get("pushed_at"),
        "archived": bool(item.get("archived")),
        "fork": bool(item.get("fork")),
        "default_branch": item.get("default_branch"),
        "size_kb": item.get("size"),
        "matches": [],
    }


@dataclass
class WindowProgress:
    record: dict[str, Any]
    total_count: int
    max_pages: int
    received: int = 0
    malformed: int = 0
    duplicate_items: int = 0
    counts_changed: bool = False
    seen_ids: set[int] = field(default_factory=set)

    @property
    def pages_needed(self) -> int:
        return (min(self.total_count, 1000) + 99) // 100

    def consume(self, response: dict[str, Any], page: int, malformed: int) -> None:
        self.record["pages"] = page
        self.record.setdefault("page_observations", []).append(
            {
                "page": page,
                "total_count": response["total_count"],
                "received": len(response["items"]),
                "incomplete_results": response["incomplete_results"],
            }
        )
        self.record["incomplete_results"] = (
            self.record.get("incomplete_results", False) or response["incomplete_results"]
        )
        for item in response["items"]:
            if isinstance(item, dict) and isinstance(item.get("id"), int):
                self.duplicate_items += item["id"] in self.seen_ids
                self.seen_ids.add(item["id"])
        self.malformed += malformed
        self.received += len(response["items"])
        self.counts_changed |= response["total_count"] != self.total_count

    def finish(self) -> None:
        incomplete = any(
            (
                self.record["incomplete_results"],
                self.total_count > 1000,
                self.pages_needed > self.max_pages,
                self.malformed,
                self.received < min(self.total_count, 1000),
                self.duplicate_items,
                self.counts_changed,
            )
        )
        self.record.update(
            received=self.received,
            malformed_items=self.malformed,
            duplicate_items=self.duplicate_items,
        )
        self.record.setdefault("status", "partial" if incomplete else "complete")
        if self.total_count > 1000:
            self.record["limit_reason"] = (
                "More than 1000 matches remain within one creation day; narrow the query or star band."
            )
        elif self.pages_needed > self.max_pages:
            self.record["limit_reason"] = "Configured page limit reached."


class SearchRun:
    def __init__(self, client, *, since: date, until: date, max_pages: int = 10, workers: int = 1):
        if since > until or not 1 <= max_pages <= 10 or not 1 <= workers <= 4:
            raise ResearchError("Invalid date range, page limit (1–10), or worker count (1–4).")
        self.client = client
        self.since, self.until = since, until
        self.max_pages, self.workers = max_pages, workers
        self.records: list[dict[str, Any]] = []
        self.candidates: dict[int, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def _record(self, record: dict[str, Any]) -> None:
        with self._lock:
            self.records.append(record)

    def _page(self, query: str, page: int) -> dict[str, Any]:
        endpoint = "/search/repositories?" + urlencode(
            {"q": query, "per_page": 100, "page": page, "sort": "updated", "order": "desc"}
        )
        data = self.client.get(endpoint)
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise ResearchError("GitHub search response has no valid items array.")
        count = data.get("total_count")
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise ResearchError("GitHub search response has no valid total_count.")
        if not isinstance(data.get("incomplete_results"), bool):
            raise ResearchError("GitHub search response has no valid incomplete_results flag.")
        return data

    def _merge(self, items: list[dict[str, Any]], plan_id: str, query: str, page: int) -> int:
        malformed = 0
        for index, item in enumerate(items):
            try:
                candidate = normalize_candidate(item)
            except (ResearchError, KeyError, TypeError, ValueError):
                malformed += 1
                continue
            match = {
                "query_id": plan_id,
                "query": query,
                "page": page,
                "rank": (page - 1) * 100 + index + 1,
            }
            with self._lock:
                current = self.candidates.setdefault(candidate["id"], candidate)
                if match not in current["matches"]:
                    current["matches"].append(match)
        return malformed

    @staticmethod
    def _failure(record: dict[str, Any], exc: ResearchError) -> None:
        record.update(
            status="budget_exhausted" if isinstance(exc, BudgetExhausted) else "failed",
            error=str(exc),
        )

    def _later_pages(self, planned, query, progress):
        for page in range(2, min(progress.pages_needed, self.max_pages) + 1):
            yield []
            try:
                response = self._page(query, page)
            except ResearchError as exc:
                self._failure(progress.record, exc)
                break
            malformed = self._merge(response["items"], planned["id"], query, page)
            progress.consume(response, page, malformed)
            if not response["items"]:
                break

    def _scan(self, planned: dict[str, str], start: date, end: date):
        """Yield after each page, allowing all other queries their next turn."""
        query = f"{planned['query']} created:{start.isoformat()}..{end.isoformat()}"
        record: dict[str, Any] = {
            "query_id": planned["id"],
            "query": query,
            "since": start.isoformat(),
            "until": end.isoformat(),
            "pages": 0,
        }
        try:
            first = self._page(query, 1)
        except ResearchError as exc:
            self._failure(record, exc)
            self._record(record)
            return
        record["total_count"] = first["total_count"]
        progress = WindowProgress(record, first["total_count"], self.max_pages)
        progress.consume(first, 1, self._merge(first["items"], planned["id"], query, 1))
        needs_partition = first["total_count"] > 1000 or first["incomplete_results"]
        if needs_partition and start < end:
            midpoint = start + timedelta(days=(end - start).days // 2)
            record.update(
                status="partitioned", malformed_items=progress.malformed, received=progress.received
            )
            self._record(record)
            yield [
                self._scan(planned, start, midpoint),
                self._scan(planned, midpoint + timedelta(days=1), end),
            ]
            return
        yield from self._later_pages(planned, query, progress)
        progress.finish()
        self._record(record)

    def run(self, plan: list[dict[str, str]], brief: str = "") -> dict[str, Any]:
        # A breadth-first, page-sized round-robin prevents one broad query from
        # consuming the shared budget before other semantic queries are tried.
        active = [self._scan(planned, self.since, self.until) for planned in plan]

        def advance(scan):
            try:
                children = next(scan)
                return [scan, *children]
            except StopIteration:
                return []

        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            while active:
                active = [scan for group in pool.map(advance, active) for scan in group]
        candidates = list(self.candidates.values())
        for candidate in candidates:
            candidate["matches"].sort(key=lambda m: (m["query_id"], m["query"], m["rank"]))
        candidates.sort(
            key=lambda c: (
                -len({m["query_id"] for m in c["matches"]}),
                min(m["rank"] for m in c["matches"]),
                c["full_name"].lower(),
            )
        )
        records = sorted(
            self.records,
            key=lambda r: (
                int(r["query_id"][1:]),
                r["since"],
                -date.fromisoformat(r["until"]).toordinal(),
            ),
        )
        failed = any(r["status"] not in {"complete", "partitioned"} for r in records)
        return {
            "schema": "repo-research/search-v1",
            "generated_at": utc_now(),
            "brief": brief,
            "status": "partial" if failed else "complete",
            "scope": "Completed means the recorded query windows completed, not exhaustive GitHub recall.",
            "query_plan": plan,
            "requests": self.client.stats(),
            "coverage": records,
            "candidate_count": len(candidates),
            "zero_star_count": sum(c["stars"] == 0 for c in candidates),
            "candidates": candidates,
        }
