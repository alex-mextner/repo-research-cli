import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from repo_research.common import BudgetExhausted
from repo_research.github import GitHubClient
from repo_research.search import SearchRun, query_plan


def candidate(identifier=1, stars=0):
    return {
        "id": identifier,
        "full_name": f"maker/project-{identifier}",
        "private": False,
        "stargazers_count": stars,
        "description": "A printable newspaper",
        "default_branch": "main",
    }


class FakeClient:
    def __init__(self, responder, budget=100):
        self.responder, self.budget, self.calls = responder, budget, []

    def get(self, endpoint):
        if len(self.calls) >= self.budget:
            raise BudgetExhausted("Budget exhausted.")
        self.calls.append(endpoint)
        return self.responder(endpoint)

    def stats(self):
        return {"requests": len(self.calls), "max_requests": self.budget}


class SearchTests(unittest.TestCase):
    def test_plan_includes_zero_stars_and_historical_repos(self):
        plan = query_plan(["newspaper"])
        self.assertEqual([p["star_band"] for p in plan], ["0", "1..20", "21..200", ">200"])
        self.assertTrue(all("in:name,description,readme" in p["query"] for p in plan))
        self.assertTrue(all("pushed:" not in p["query"] for p in plan))

    def test_semantic_queries_get_turns_before_recursive_children_or_second_pages(self):
        for count in (150, 1001):
            client = FakeClient(
                lambda _, count=count: {
                    "total_count": count,
                    "incomplete_results": False,
                    "items": [candidate()],
                },
                budget=2,
            )
            plan = query_plan(["wide", "precise"], ["0"])
            result = SearchRun(client, since=date(2025, 1, 1), until=date(2025, 1, 2)).run(plan)
            called = [parse_qs(urlsplit(url).query)["q"][0] for url in client.calls]
            self.assertIn("wide", called[0])
            self.assertIn("precise", called[1])
            self.assertEqual(result["status"], "partial")
        self.assertEqual(
            [p["original"] for p in query_plan(["wide", "precise"])[:2]], ["wide", "precise"]
        )

    def test_partitions_without_date_gaps_and_keeps_probe_evidence(self):
        def respond(endpoint):
            q = parse_qs(urlsplit(endpoint).query)["q"][0]
            if "created:2025-01-01..2025-01-02" in q:
                return {"total_count": 1001, "incomplete_results": False, "items": [candidate(3)]}
            identifier = 1 if "2025-01-01..2025-01-01" in q else 2
            return {"total_count": 1, "incomplete_results": False, "items": [candidate(identifier)]}

        client = FakeClient(respond)
        result = SearchRun(client, since=date(2025, 1, 1), until=date(2025, 1, 2)).run(
            query_plan(["paper"], ["0"])
        )
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["zero_star_count"], 3)
        self.assertEqual(len(client.calls), 3)
        self.assertEqual(sum(r["status"] == "partitioned" for r in result["coverage"]), 1)

    def test_budget_failure_preserves_results_and_partial_status(self):
        client = FakeClient(
            lambda _: {"total_count": 1001, "incomplete_results": False, "items": [candidate()]},
            budget=1,
        )
        result = SearchRun(client, since=date(2025, 1, 1), until=date(2025, 1, 2)).run(
            query_plan(["paper"], ["0"])
        )
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(sum(r["status"] == "budget_exhausted" for r in result["coverage"]), 2)

    def test_unshardable_timeout_and_page_cap_are_explicit(self):
        client = FakeClient(
            lambda _: {
                "total_count": 201,
                "incomplete_results": True,
                "items": [candidate(i) for i in range(1, 101)],
            }
        )
        result = SearchRun(client, since=date(2025, 1, 1), until=date(2025, 1, 1), max_pages=1).run(
            query_plan(["paper"], ["0"])
        )
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["coverage"][0]["limit_reason"], "Configured page limit reached.")
        self.assertTrue(result["coverage"][0]["incomplete_results"])

    def test_invalid_response_is_failure_not_empty_success(self):
        client = FakeClient(lambda _: {"message": "rate limited"})
        result = SearchRun(client, since=date(2025, 1, 1), until=date(2025, 1, 1)).run(
            query_plan(["paper"], ["0"])
        )
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["candidate_count"], 0)

    def test_duplicate_page_results_do_not_claim_complete_coverage(self):
        def respond(endpoint):
            page = parse_qs(urlsplit(endpoint).query)["page"][0]
            items = [candidate(i) for i in range(1, 101)] if page == "1" else [candidate(1)]
            return {"total_count": 101, "incomplete_results": False, "items": items}

        result = SearchRun(FakeClient(respond), since=date(2025, 1, 1), until=date(2025, 1, 1)).run(
            query_plan(["paper"], ["0"])
        )
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["coverage"][0]["duplicate_items"], 1)
        self.assertEqual(result["candidate_count"], 100)

    def test_malformed_or_private_results_are_not_exported(self):
        private = candidate(2)
        private["private"] = True
        client = FakeClient(
            lambda _: {
                "total_count": 3,
                "incomplete_results": False,
                "items": [candidate(), private, "bad"],
            }
        )
        result = SearchRun(client, since=date(2025, 1, 1), until=date(2025, 1, 1)).run(
            query_plan(["paper"], ["0"])
        )
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["status"], "partial")

    def test_cache_does_not_spend_budget_or_store_token(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(os.environ, {"GH_TOKEN": "private-test-token"}),
        ):
            client = GitHubClient(transport="http", cache_dir=Path(directory), max_requests=1)
            with patch.object(client, "_get_http", return_value={"id": 1}) as fetch:
                self.assertEqual(client.get("/repos/a/b"), {"id": 1})
                self.assertEqual(client.get("/repos/a/b"), {"id": 1})
                self.assertEqual(fetch.call_count, 1)
                self.assertEqual(client.stats()["cache_hits"], 1)
                with self.assertRaises(BudgetExhausted):
                    client.get("/repos/a/c")
            self.assertNotIn("private-test-token", next(Path(directory).glob("*.json")).read_text())

    def test_cache_write_failure_retains_the_fetched_data(self):
        with tempfile.TemporaryDirectory() as directory:
            client = GitHubClient(transport="http", cache_dir=Path(directory), max_requests=1)
            with (
                patch.object(client, "_get_http", return_value={"id": 1}),
                patch("repo_research.github.write_json", side_effect=PermissionError("read-only")),
            ):
                self.assertEqual(client.get("/repos/a/b"), {"id": 1})
            self.assertEqual(client.stats()["cache_write_errors"], 1)


if __name__ == "__main__":
    unittest.main()
