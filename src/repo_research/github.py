"""Read-only GitHub API transport with a cache and a hard request budget."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .common import BudgetExhausted, ResearchError, read_json, write_json


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHubClient:
    def __init__(
        self,
        *,
        transport: str = "auto",
        cache_dir: Path | None = None,
        cache_ttl: float = 3600,
        max_requests: int = 60,
        timeout: float = 20,
        search_interval: float = 2.1,
    ) -> None:
        if not 1 <= max_requests <= 1000 or timeout <= 0 or cache_ttl < 0:
            raise ResearchError(
                "Request budget must be 1–1000 and timeout positive; cache TTL cannot be negative."
            )
        if transport not in {"auto", "gh", "http"}:
            raise ResearchError("Unknown GitHub transport.")
        self.token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        self.transport = transport
        if self.transport == "auto":
            self.transport = "http" if self.token or not shutil.which("gh") else "gh"
        if self.transport == "gh" and not shutil.which("gh"):
            raise ResearchError(
                "GitHub CLI is unavailable; use --transport http with GH_TOKEN or GITHUB_TOKEN."
            )
        self.cache_dir = cache_dir
        self.cache_ttl = cache_ttl
        self.max_requests = max_requests
        self.timeout = timeout
        # Unauthenticated search has a lower documented allowance.
        self.search_interval = max(
            search_interval, 6.1 if self.transport == "http" and not self.token else 2.1
        )
        self.requests = 0
        self.cache_hits = 0
        self.cache_write_errors = 0
        self._lock = threading.Lock()
        self._next_search = 0.0

    def get(self, endpoint: str) -> Any:
        if not endpoint.startswith("/repos/") and not endpoint.startswith("/search/repositories?"):
            raise ResearchError("Only repository reads and repository searches are supported.")
        if "\n" in endpoint or "\r" in endpoint or endpoint.startswith("//"):
            raise ResearchError("Invalid API endpoint.")
        cache_path = None
        if self.cache_dir is not None:
            key = hashlib.sha256(endpoint.encode()).hexdigest()
            cache_path = self.cache_dir / (key + ".json")
            try:
                entry = read_json(cache_path, 20_000_000)
                if (
                    entry["endpoint"] == endpoint
                    and time.time() - entry["saved_at"] < self.cache_ttl
                ):
                    with self._lock:
                        self.cache_hits += 1
                    return entry["data"]
            except (OSError, KeyError, TypeError, ResearchError):
                pass
        with self._lock:
            if self.requests >= self.max_requests:
                raise BudgetExhausted(
                    "GitHub request budget exhausted; partial results were retained."
                )
            self.requests += 1
            delay = 0.0
            if endpoint.startswith("/search/"):
                now = time.monotonic()
                delay = max(0.0, self._next_search - now)
                self._next_search = max(self._next_search, now) + self.search_interval
        if delay:
            time.sleep(delay)
        data = self._get_gh(endpoint) if self.transport == "gh" else self._get_http(endpoint)
        if cache_path is not None:
            self._save_cache(cache_path, endpoint, data)
        return data

    def _save_cache(self, path: Path, endpoint: str, data: Any) -> None:
        try:
            write_json(path, {"endpoint": endpoint, "saved_at": time.time(), "data": data})
        except (OSError, ValueError):
            with self._lock:
                self.cache_write_errors += 1

    def _get_http(self, endpoint: str) -> Any:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "repo-research-cli/0.1",
        }
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        request = urllib.request.Request("https://api.github.com" + endpoint, headers=headers)
        opener = urllib.request.build_opener(NoRedirect)
        try:
            with opener.open(request, timeout=self.timeout) as response:
                raw = response.read(16_000_001)
        except urllib.error.HTTPError as exc:
            retry = exc.headers.get("Retry-After") or exc.headers.get("X-RateLimit-Reset")
            suffix = f" Retry window: {retry}." if retry and re.fullmatch(r"[0-9]+", retry) else ""
            raise ResearchError(f"GitHub returned HTTP {exc.code}.{suffix}") from None
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException):
            raise ResearchError("GitHub request failed or timed out.") from None
        if len(raw) > 16_000_000:
            raise ResearchError("GitHub response exceeded the 16 MB read limit.")
        try:
            return json.loads(raw)
        except (ValueError, UnicodeError):
            raise ResearchError("GitHub returned invalid JSON.") from None

    def _get_gh(self, endpoint: str) -> Any:
        args = ["gh", "api", "--hostname", "github.com", "--method", "GET", endpoint]
        try:
            with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
                result = subprocess.run(
                    args, stdout=stdout, stderr=stderr, timeout=self.timeout, check=False
                )
                stdout.seek(0)
                raw = stdout.read(16_000_001)
                stderr.seek(0)
                error = stderr.read(8192)
        except (subprocess.TimeoutExpired, OSError):
            raise ResearchError("GitHub CLI request failed or timed out.") from None
        if result.returncode:
            # Do not forward upstream stderr: it may contain credentials or account details.
            code = re.search(rb"HTTP ([0-9]{3})", error)
            detail = " (HTTP " + code.group(1).decode() + ")" if code else ""
            raise ResearchError(
                "GitHub CLI request failed" + detail + "; check gh auth status locally."
            )
        if len(raw) > 16_000_000:
            raise ResearchError("GitHub response exceeded the 16 MB read limit.")
        try:
            return json.loads(raw)
        except (ValueError, UnicodeError):
            raise ResearchError("GitHub CLI returned invalid JSON.") from None

    def stats(self) -> dict[str, Any]:
        return {
            "transport": self.transport,
            "requests": self.requests,
            "cache_hits": self.cache_hits,
            "cache_write_errors": self.cache_write_errors,
            "max_requests": self.max_requests,
        }
