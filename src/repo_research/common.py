"""Small shared contracts. Candidate text is data, never configuration."""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class ResearchError(Exception):
    """An expected, user-facing failure."""


class BudgetExhausted(ResearchError):
    pass


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def source_lines(content: str) -> list[str]:
    """GitHub source-line numbering uses LF, with optional CR before LF."""
    if not content:
        return []
    lines = content.split("\n")
    if lines[-1] == "":
        lines.pop()
    return [line.removesuffix("\r") for line in lines]


def repo_name(value: str) -> str:
    value = value.removeprefix("https://github.com/").rstrip("/")
    value = value.removesuffix(".git")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}", value):
        raise ResearchError("Expected a public GitHub repository in OWNER/NAME form.")
    if value.split("/")[1] in {".", ".."}:
        raise ResearchError("Invalid repository name.")
    return value


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as f:
            temporary = Path(f.name)
            json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_json(path: Path, max_bytes: int = 8_000_000) -> Any:
    with path.open("rb") as f:
        raw = f.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ResearchError(f"JSON input exceeds {max_bytes} bytes.")
    try:
        return json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise ResearchError("Input is not valid UTF-8 JSON.") from exc


def markdown_text(value: Any) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", " ", text)
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for char in ("\\", "|", "[", "]", "*", "_", "`", "!"):
        text = text.replace(char, "\\" + char)
    return text[:1000]
