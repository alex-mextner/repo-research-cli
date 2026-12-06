"""CLI: plan → search → pack → classify → report."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from . import __version__
from .classify import classify
from .common import ResearchError, read_json, write_json
from .github import GitHubClient
from .pack import pack_repository, pack_text
from .report import report_markdown
from .search import SearchRun, query_plan
from .shortlist import shortlist


def _queries(args) -> list[str]:
    queries = list(args.query or [])
    if args.queries_file:
        content = read_json(args.queries_file, 100_000)
        if isinstance(content, dict):
            content = content.get("queries")
        if not isinstance(content, list) or any(not isinstance(item, str) for item in content):
            raise ResearchError(
                "Queries file must contain a string array or an object with a queries array."
            )
        queries.extend(content)
    if not queries or len(queries) > 100:
        raise ResearchError("Provide 1–100 queries using --query or --queries-file.")
    return queries


def _client(args) -> GitHubClient:
    return GitHubClient(
        transport=args.transport,
        cache_dir=args.cache_dir,
        cache_ttl=args.cache_ttl,
        max_requests=args.max_requests,
        timeout=args.request_timeout,
    )


def _transport_arguments(parser) -> None:
    parser.add_argument("--transport", choices=("auto", "gh", "http"), default="auto")
    cache_root = Path(os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache"))
    parser.add_argument("--cache-dir", type=Path, default=cache_root / "repo-research")
    parser.add_argument("--cache-ttl", type=float, default=3600)
    parser.add_argument("--max-requests", type=int, default=60)
    parser.add_argument("--request-timeout", type=float, default=20)


def _query_arguments(parser) -> None:
    parser.add_argument(
        "--query", action="append", help="Repeat for different terms or capabilities."
    )
    parser.add_argument("--queries-file", type=Path)
    parser.add_argument(
        "--star-band",
        action="append",
        help="Defaults to 0, 1..20, 21..200, >200; no floor excludes zero stars.",
    )


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="repo-research",
        description="Find public GitHub projects and inspect source evidence without executing their code.",
    )
    result.add_argument("--version", action="version", version=__version__)
    commands = result.add_subparsers(dest="command", required=True)
    plan = commands.add_parser(
        "plan", help="Show the diversified query plan without making network requests."
    )
    _query_arguments(plan)
    plan.add_argument("--output", type=Path)
    search = commands.add_parser(
        "search", help="Search, partition broad date windows, and preserve coverage receipts."
    )
    _query_arguments(search)
    _transport_arguments(search)
    search.add_argument("--brief", default="")
    search.add_argument("--since", type=date.fromisoformat, default=date(2008, 1, 1))
    search.add_argument("--until", type=date.fromisoformat, default=datetime.now(UTC).date())
    search.add_argument("--max-pages", type=int, default=10)
    search.add_argument("--workers", type=int, default=1)
    search.add_argument("--output", type=Path, required=True)
    search.add_argument("--report", type=Path)
    select = commands.add_parser(
        "shortlist", help="Filter metadata with explicit signals and a reserved zero-star quota."
    )
    select.add_argument("input", type=Path)
    select.add_argument("--term", action="append", required=True)
    select.add_argument("--limit", type=int, default=30)
    select.add_argument("--zero-star-min", type=int, default=10)
    select.add_argument("--output", type=Path, required=True)
    select.add_argument("--report", type=Path)
    pack = commands.add_parser(
        "pack", help="Read bounded public GitHub text blobs pinned to an immutable commit."
    )
    _transport_arguments(pack)
    pack.add_argument("repository")
    pack.add_argument("--ref")
    pack.add_argument("--term", action="append", default=[])
    pack.add_argument("--max-files", type=int, default=40)
    pack.add_argument("--max-bytes", type=int, default=48_000)
    pack.add_argument("--max-file-bytes", type=int, default=64_000)
    pack.add_argument("--output", type=Path, required=True)
    pack.add_argument("--text-output", type=Path)
    classifier = commands.add_parser(
        "classify", help="Explicitly send a source pack to a configured JSON classifier."
    )
    classifier.add_argument("input", type=Path)
    classifier.add_argument("--brief", required=True)
    classifier.add_argument("--model", default=os.environ.get("REPO_RESEARCH_MODEL", ""))
    classifier.add_argument("--endpoint", default="https://openrouter.ai/api/v1/chat/completions")
    classifier.add_argument("--api-key-env", default="OPENROUTER_API_KEY")
    classifier.add_argument(
        "--command-json",
        help='Trusted local JSON adapter command, e.g. ["jev-adapter"]. Never taken from the candidate repository.',
    )
    classifier.add_argument("--timeout", type=float, default=45)
    classifier.add_argument("--max-input-bytes", type=int, default=256_000)
    classifier.add_argument("--max-output-tokens", type=int, default=1500)
    classifier.add_argument("--output", type=Path, required=True)
    report = commands.add_parser(
        "report", help="Render a search, pack, or assessment JSON file as Markdown."
    )
    report.add_argument("input", type=Path)
    report.add_argument("--limit", type=int, default=50)
    report.add_argument("--output", type=Path, required=True)
    return result


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _run_search(args):
    result = SearchRun(
        _client(args),
        since=args.since,
        until=args.until,
        max_pages=args.max_pages,
        workers=args.workers,
    ).run(query_plan(_queries(args), args.star_band), args.brief)
    if args.report:
        _write_text(args.report, report_markdown(result))
    return result


def _run_pack(args):
    result = pack_repository(
        _client(args),
        args.repository,
        ref=args.ref,
        max_files=args.max_files,
        max_bytes=args.max_bytes,
        max_file_bytes=args.max_file_bytes,
        terms=args.term,
    )
    if args.text_output:
        _write_text(args.text_output, pack_text(result))
    return result


def _run_classify(args):
    command = json.loads(args.command_json) if args.command_json is not None else None
    return classify(
        read_json(args.input),
        args.brief,
        command=command,
        endpoint=args.endpoint,
        model=args.model,
        key_env=args.api_key_env,
        timeout=args.timeout,
        max_input_bytes=args.max_input_bytes,
        max_output_tokens=args.max_output_tokens,
    )


def _run_shortlist(args):
    result = shortlist(
        read_json(args.input, 64_000_000),
        args.term,
        limit=args.limit,
        zero_star_min=args.zero_star_min,
    )
    if args.report:
        _write_text(args.report, report_markdown(result))
    return result


def _run_plan(args):
    return {
        "schema": "repo-research/plan-v1",
        "queries": query_plan(_queries(args), args.star_band),
    }


RUNNERS = {
    "plan": _run_plan,
    "search": _run_search,
    "pack": _run_pack,
    "classify": _run_classify,
    "shortlist": _run_shortlist,
}


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "report":
            data = read_json(args.input, 64_000_000)
            _write_text(args.output, report_markdown(data, args.limit))
            return 0
        result = RUNNERS[args.command](args)
        if args.output:
            write_json(args.output, result)
            print(
                json.dumps(
                    {
                        "output": str(args.output),
                        "schema": result.get("schema"),
                        "status": result.get("status", "complete"),
                    },
                    ensure_ascii=False,
                )
            )
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 3 if result.get("status") == "partial" else 0
    except (ResearchError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        message = (
            str(exc)
            if isinstance(exc, ResearchError)
            else "Invalid input or file operation failed."
        )
        print(json.dumps({"error": message}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
