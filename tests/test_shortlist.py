import unittest

from repo_research.common import ResearchError
from repo_research.shortlist import shortlist, term_hit


def candidate(identifier, name, stars, description=""):
    return {
        "id": identifier,
        "full_name": name,
        "stars": stars,
        "description": description,
        "topics": [],
    }


class ShortlistTests(unittest.TestCase):
    def test_separator_terms_are_rejected_and_normalized_duplicates_count_once(self):
        search = {
            "schema": "repo-research/search-v1",
            "status": "complete",
            "candidates": [candidate(1, "maker/tool", 0, "RSS reader")],
        }
        with self.assertRaises(ResearchError):
            shortlist(search, ["_"], limit=1, zero_star_min=0)
        result = shortlist(search, ["rss_reader", "rss-reader"], limit=1, zero_star_min=0)
        self.assertEqual(result["terms"], ["rss reader"])
        self.assertEqual(result["candidates"][0]["metadata_score"], 3)

    def test_punctuation_and_repeated_spaces_are_normalized_on_both_sides(self):
        for term, text in [
            ("e-paper", "An e-paper screen"),
            ("rss_reader", "An RSS reader"),
            ("personal  newspaper", "Personal-newspaper"),
        ]:
            self.assertTrue(term_hit(term, text))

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
