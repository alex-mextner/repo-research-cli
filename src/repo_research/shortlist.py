"""Cheap, explainable metadata triage; this is not an implementation assessment."""

from __future__ import annotations

import re
from typing import Any

from .common import ResearchError, repo_name, utc_now


def normalized_term(text: str) -> str:
    return re.sub(r"[-_\s]+", " ", text.casefold()).strip()


def term_hit(term: str, text: str) -> bool:
    # Whole words prevent "print" from matching "fingerprint"; hyphens are spaces.
    normalized = normalized_term(text)
    term = normalized_term(term)
    if not term:
        return False
    pattern = r"(?<!\w)" + re.escape(term).replace(r"\ ", r"\s+") + r"(?!\w)"
    return re.search(pattern, normalized) is not None


def metadata_signals(candidate: dict[str, Any], terms: list[str]) -> list[dict[str, Any]]:
    signals = []
    fields = (
        ("name", candidate["full_name"].split("/", 1)[1], 4),
        ("description", str(candidate.get("description") or ""), 3),
        ("topics", " ".join(str(x) for x in candidate.get("topics", [])), 2),
    )
    for field, text, weight in fields:
        for term in terms:
            if term_hit(term, text):
                signals.append({"field": field, "term": term, "weight": weight})
    return signals


def rank_candidates(candidates, terms):
    ranked = []
    for candidate in candidates:
        repo_name(candidate["full_name"])
        signals = metadata_signals(candidate, terms)
        if signals:
            ranked.append(
                {
                    **candidate,
                    "metadata_signals": signals,
                    "metadata_score": sum(s["weight"] for s in signals),
                }
            )
    ranked.sort(key=lambda c: (-c["metadata_score"], c["full_name"].casefold()))
    return ranked


def reserve_candidates(ranked, limit, zero_star_min):
    reserved = [c for c in ranked if c["stars"] == 0][:zero_star_min]
    selected = {c["id"]: c for c in reserved}
    for candidate in ranked:
        if len(selected) >= limit:
            break
        selected.setdefault(candidate["id"], candidate)
    return sorted(
        selected.values(), key=lambda c: (-c["metadata_score"], c["full_name"].casefold())
    )


def shortlist(
    search: dict[str, Any], terms: list[str], *, limit: int = 30, zero_star_min: int = 10
) -> dict[str, Any]:
    if (
        not isinstance(search, dict)
        or search.get("schema") != "repo-research/search-v1"
        or not isinstance(search.get("candidates"), list)
    ):
        raise ResearchError("Shortlisting requires a repo-research/search-v1 input.")
    if any(not normalized_term(term) for term in terms):
        raise ResearchError("Shortlist terms must contain text after separator normalization.")
    terms = list(dict.fromkeys(normalized_term(term) for term in terms))
    if not terms or len(terms) > 30 or any(len(term) > 100 for term in terms):
        raise ResearchError("Provide 1-30 terms, each no longer than 100 characters.")
    if not 1 <= limit <= 500 or not 0 <= zero_star_min <= limit:
        raise ResearchError(
            "Shortlist limit must be 1-500, with a zero-star quota between zero and the limit."
        )
    ranked = rank_candidates(search["candidates"], terms)
    candidates = reserve_candidates(ranked, limit, zero_star_min)
    return {
        "schema": "repo-research/shortlist-v1",
        "generated_at": utc_now(),
        "status": "complete",
        "search_status": search.get("status"),
        "scope": "Metadata triage only; neither source implementation nor quality was assessed. The input search remains the full receipt.",
        "terms": terms,
        "limit": limit,
        "zero_star_min": zero_star_min,
        "input_count": len(search["candidates"]),
        "metadata_match_count": len(ranked),
        "unmatched_count": len(search["candidates"]) - len(ranked),
        "candidate_count": len(candidates),
        "zero_star_count": sum(c["stars"] == 0 for c in candidates),
        "candidates": candidates,
    }
