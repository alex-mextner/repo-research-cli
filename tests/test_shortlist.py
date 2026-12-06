import unittest

from repo_research.shortlist import shortlist


def candidate(identifier, name, stars, description=""):
    return {
        "id": identifier,
        "full_name": name,
        "stars": stars,
        "description": description,
        "topics": [],
    }


class ShortlistTests(unittest.TestCase):
    def test_whole_words_explanations_and_zero_star_reservation(self):
        search = {
            "schema": "repo-research/search-v1",
            "status": "partial",
            "candidates": [
                candidate(1, "maker/newspaper", 2000, "Print a newspaper"),
                candidate(2, "maker/newspaper-print", 1000, "Print a newspaper"),
                candidate(3, "maker/tiny-paper", 0, "An experimental newspaper"),
                candidate(4, "maker/fingerprint", 0, "Device identification"),
            ],
        }
        result = shortlist(search, ["newspaper", "print"], limit=2, zero_star_min=1)
        self.assertEqual({c["id"] for c in result["candidates"]}, {2, 3})
        self.assertEqual(result["metadata_match_count"], 3)
        self.assertEqual(result["search_status"], "partial")
        self.assertEqual(result["zero_star_count"], 1)
        self.assertTrue(result["candidates"][0]["metadata_signals"])

    def test_popularity_does_not_change_metadata_score(self):
        search = {
            "schema": "repo-research/search-v1",
            "status": "complete",
            "candidates": [
                candidate(1, "maker/a", 0, "Print newspaper"),
                candidate(2, "maker/b", 100000, "Print newspaper"),
            ],
        }
        result = shortlist(search, ["newspaper"], limit=2, zero_star_min=0)
        self.assertEqual(
            result["candidates"][0]["metadata_score"], result["candidates"][1]["metadata_score"]
        )


if __name__ == "__main__":
    unittest.main()
