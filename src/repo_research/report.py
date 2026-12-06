"""Human-readable reports with candidate content escaped."""

from __future__ import annotations

from typing import Any

from .common import ResearchError, markdown_text, repo_name


def search_report(data: dict[str, Any], limit: int) -> list[str]:
    lines = [
        "# Repository research",
        "",
        f"Status: **{markdown_text(data['status'])}**.",
        "",
        markdown_text(data["scope"]),
        "",
        f"Found {data['candidate_count']} unique repositories, including {data['zero_star_count']} with zero stars.",
        "",
        "Retrieval order is not an assessment of quality. Stars are shown as context, not a quality score.",
        "",
        "| Repository | Stars | Description | License metadata |",
        "|---|---:|---|---|",
    ]
    for item in data["candidates"][:limit]:
        name = repo_name(item["full_name"])
        lines.append(
            f"| [{markdown_text(name)}](https://github.com/{name}) | {item['stars']} | {markdown_text(item['description'])} | {markdown_text(item['license'] or 'unknown')} |"
        )
    if len(data["candidates"]) > limit:
        lines.extend(
            ["", f"Showing {limit} candidates; the JSON file retains the complete retrieved set."]
        )
    lines.extend(
        [
            "",
            "## Coverage",
            "",
            "| Query | Date window | Status | Matches / received |",
            "|---|---|---|---|",
        ]
    )
    for record in data["coverage"]:
        lines.append(
            f"| {markdown_text(record['query_id'])} | {record['since']}–{record['until']} | {markdown_text(record['status'])} | {record.get('total_count', '?')} / {record.get('received', '?')} |"
        )
        if record.get("error") or record.get("limit_reason"):
            lines.append(
                f"| | | {markdown_text(record.get('error') or record.get('limit_reason'))} | |"
            )
    lines.extend(["", "## Queries", ""])
    for planned in data["query_plan"]:
        lines.append(f"- **{planned['id']}**: {markdown_text(planned['query'])}")
    return lines


def pack_report(data: dict[str, Any], limit: int) -> list[str]:
    lines = [
        "# Source evidence pack",
        "",
        f"Repository: {markdown_text(data['repository'])}",
        "",
        f"Commit: {markdown_text(data['commit'])}",
        "",
        markdown_text(data["scope"]),
        "",
        f"Status: {markdown_text(data['status'])}; {len(data['files'])} files; {data['source_bytes']} source bytes.",
        f"License metadata: {markdown_text(data.get('metadata_license') or 'unknown')}.",
        f"Tree truncated: {bool(data.get('tree_truncated'))}; read errors: {markdown_text(data.get('error_count', 0))}.",
        f"Request accounting: {markdown_text(data.get('requests', {}))}.",
        "",
        "| File | Lines | Bytes |",
        "|---|---:|---:|",
    ]
    for file in data["files"][:limit]:
        lines.append(f"| {markdown_text(file['path'])} | {file['line_end']} | {file['bytes']} |")
    if len(data["files"]) > limit:
        lines.extend(
            [
                "",
                f"Showing {limit} of {len(data['files'])} files; JSON retains every included file.",
            ]
        )
    lines.extend(["", "## Omitted files", ""])
    for reason, count in data["omission_counts"].items():
        lines.append(f"- {markdown_text(reason)}: {count}")
    return lines


def assessment_report(data: dict[str, Any], limit: int) -> list[str]:
    assessment = data["assessment"]
    lines = [
        "# Repository assessment",
        "",
        f"Repository: {markdown_text(data['repository'])}",
        "",
        f"Commit: {markdown_text(data['commit'])}",
        "",
        f"Disposition: **{markdown_text(assessment['disposition'])}**",
        f"Relevance: {markdown_text(assessment.get('relevance'))}; confidence: {markdown_text(assessment.get('confidence'))}.",
        f"License assessment: {markdown_text(assessment.get('license_assessment') or 'unknown')}.",
        f"Provider: {markdown_text(data.get('provider', {}))}.",
        "",
        markdown_text(assessment["summary"]),
        "",
        markdown_text(data["limitations"]),
        "",
        "## Evidence",
        "",
    ]
    for item in assessment["evidence"][:limit]:
        lines.append(
            f"- {markdown_text(item['path'])}, lines {item['line_start']}–{item['line_end']}: {markdown_text(item['reason'])}"
        )
        lines.extend(["", f"> {markdown_text(item['quote'])}", ""])
    if len(assessment["evidence"]) > limit:
        lines.append(
            f"Showing {limit} of {len(assessment['evidence'])} evidence entries; JSON retains all."
        )
    lines.extend(["## Unknowns", ""])
    lines.extend(f"- {markdown_text(item)}" for item in assessment["unknowns"][:limit])
    if len(assessment["unknowns"]) > limit:
        lines.append(
            f"Showing {limit} of {len(assessment['unknowns'])} unknowns; JSON retains all."
        )
    lines.extend(["", "## Useful ideas", ""])
    lines.extend(f"- {markdown_text(item)}" for item in assessment.get("useful_ideas", [])[:limit])
    if len(assessment.get("useful_ideas", [])) > limit:
        lines.append(
            f"Showing {limit} of {len(assessment['useful_ideas'])} useful ideas; JSON retains all."
        )
    return lines


def shortlist_report(data: dict[str, Any], limit: int) -> list[str]:
    lines = [
        "# Repository shortlist",
        "",
        markdown_text(data["scope"]),
        "",
        f"Input search status: {markdown_text(data['search_status'])}. Selected {data['candidate_count']} of {data['input_count']} retrieved repositories.",
        "",
        f"Metadata matches: {data['metadata_match_count']}; zero-star selections: {data['zero_star_count']}.",
        "",
        "| Repository | Stars | Metadata signals |",
        "|---|---:|---|",
    ]
    for candidate in data["candidates"][:limit]:
        name = repo_name(candidate["full_name"])
        signals = "; ".join(f"{s['term']} in {s['field']}" for s in candidate["metadata_signals"])
        lines.append(
            f"| [{markdown_text(name)}](https://github.com/{name}) | {candidate['stars']} | {markdown_text(signals)} |"
        )
    return lines


REPORTERS = {
    "repo-research/search-v1": search_report,
    "repo-research/pack-v1": pack_report,
    "repo-research/classification-v1": assessment_report,
    "repo-research/shortlist-v1": shortlist_report,
}


def report_markdown(data: dict[str, Any], limit: int = 50) -> str:
    if not isinstance(data, dict):
        raise ResearchError("Report input must be a JSON object.")
    if not 1 <= limit <= 1000:
        raise ResearchError("Report limit must be between 1 and 1000.")
    reporter = REPORTERS.get(str(data.get("schema")))
    if reporter is None:
        raise ResearchError("Unknown report schema.")
    return "\n".join(reporter(data, limit)) + "\n"
