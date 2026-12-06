import base64
import hashlib
import json
import sys
import unittest

from repo_research.classify import classifier_input, classify, validate_result
from repo_research.common import BudgetExhausted, ResearchError
from repo_research.pack import excluded_reason, pack_repository, pack_text
from repo_research.report import report_markdown

COMMIT = "a" * 40
TREE = "b" * 40


class PackClient:
    def __init__(self, files, extra_entries=None, corrupt=False):
        self.entries, self.blobs, self.calls = [], {}, []
        for path, text in files.items():
            raw = text.encode()
            sha = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            self.entries.append(
                {"path": path, "type": "blob", "mode": "100644", "size": len(raw), "sha": sha}
            )
            self.blobs[sha] = {
                "encoding": "base64",
                "content": base64.b64encode(raw + (b"!" if corrupt else b"")).decode(),
            }
        self.entries += extra_entries or []

    def get(self, endpoint):
        self.calls.append(endpoint)
        if endpoint == "/repos/maker/paper":
            return {"private": False, "default_branch": "main", "description": "Print a newspaper"}
        if "/commits/" in endpoint:
            return {"sha": COMMIT, "commit": {"tree": {"sha": TREE}}}
        if "/git/trees/" in endpoint:
            return {"tree": self.entries, "truncated": False}
        if "/git/blobs/" in endpoint:
            return self.blobs[endpoint.rsplit("/", 1)[-1]]
        raise AssertionError(endpoint)

    def stats(self):
        return {"requests": len(self.calls)}


class PackTests(unittest.TestCase):
    def test_pack_pins_sha_and_omits_secrets_without_reading_env_or_symlinks(self):
        client = PackClient(
            {
                "README.md": "Print RSS as PDF.\n",
                "main.py": "print('hello')\n",
                ".env": "API_KEY=do-not-read\n",
                "credentials.json": "do-not-read",
                "src/auth.py": 'api_key = "sk-' + "x" * 40 + '"\n',
            },
            [{"path": "outside.py", "type": "blob", "mode": "120000", "size": 20, "sha": "c" * 40}],
        )
        result = pack_repository(client, "maker/paper")
        self.assertEqual(result["commit"], COMMIT)
        self.assertEqual({f["path"] for f in result["files"]}, {"README.md", "main.py"})
        self.assertEqual(result["omission_counts"]["credential_filename"], 2)
        self.assertEqual(result["omission_counts"]["not_regular_file"], 1)
        self.assertEqual(result["omission_counts"]["possible_secret"], 1)
        self.assertEqual(len(client.calls), 6)
        self.assertNotIn("sk-", pack_text(result))

    def test_tampered_blob_is_not_accepted(self):
        result = pack_repository(PackClient({"README.md": "hi\n"}, corrupt=True), "maker/paper")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["files"], [])

    def test_budget_is_explicit_and_whole_files_remain_intact(self):
        result = pack_repository(
            PackClient({"README.md": "a" * 800, "main.py": "b" * 800}),
            "maker/paper",
            max_bytes=1000,
        )
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["source_bytes"], 800)
        self.assertEqual(result["omission_counts"]["total_byte_limit"], 1)

    def test_source_is_selected_before_large_tests_or_nested_readmes(self):
        client = PackClient(
            {
                "README.md": "Project purpose.\n",
                "src/render.py": "render()\n" * 50,
                "training/README.md": "Training notes.\n" * 50,
                "tests/test_render.py": "assert rendered\n" * 50,
            }
        )
        result = pack_repository(client, "maker/paper", max_bytes=1000, terms=["render"])
        self.assertIn("src/render.py", {f["path"] for f in result["files"]})
        self.assertEqual(result["files"][0]["path"], "README.md")

    def test_path_validation_rejects_escape_and_controls(self):
        for path in ("../outside.py", "/outside.py", "src/../../outside.py", "a\\b.py", "a\n.py"):
            self.assertEqual(
                excluded_reason({"path": path, "mode": "100644", "type": "blob"}), "invalid_path"
            )

    def test_budget_failure_stops_blob_requests_and_bounds_diagnostics(self):
        client = PackClient({f"src/{i}.py": "print('sample')\n" for i in range(3000)})
        original = client.get
        blob_calls = []

        def limited(endpoint):
            if "/git/blobs/" in endpoint:
                blob_calls.append(endpoint)
                raise BudgetExhausted("No requests left.")
            return original(endpoint)

        client.get = limited
        result = pack_repository(client, "maker/paper")
        self.assertEqual(len(blob_calls), 1)
        self.assertEqual(result["omission_counts"]["budget_exhausted"], 3000)
        self.assertEqual(len(result["omissions"]), 2000)
        self.assertEqual(len(result["errors"]), 1)
        self.assertEqual(result["status"], "partial")


def answer():
    return {
        "disposition": "study",
        "relevance": 0.8,
        "confidence": 0.7,
        "summary": "Provides a relevant printing primitive.",
        "evidence": [
            {
                "path": "main.py",
                "line_start": 1,
                "line_end": 1,
                "quote": "print('hello')",
                "reason": "Observed source statement.",
            }
        ],
        "unknowns": ["Runtime behavior was not tested."],
        "useful_ideas": [],
        "license_assessment": "unknown",
    }


class ClassifierTests(unittest.TestCase):
    def setUp(self):
        self.pack = pack_repository(PackClient({"main.py": "print('hello')\n"}), "maker/paper")

    def test_evidence_quote_must_exist_at_cited_lines(self):
        self.assertEqual(validate_result(answer(), self.pack)["disposition"], "study")
        wrong = answer()
        wrong["evidence"][0]["quote"] = "this was invented"
        with self.assertRaises(ResearchError):
            validate_result(wrong, self.pack)
        wrong = answer()
        wrong["evidence"][0]["path"] = "omitted.py"
        with self.assertRaises(ResearchError):
            validate_result(wrong, self.pack)

    def test_popularity_not_in_classifier_input_and_input_budget_enforced(self):
        self.pack["stars"] = 12345
        payload = classifier_input(self.pack, "newspaper", 10000)
        self.assertNotIn(b'"stars"', payload)
        self.assertNotIn(b"12345", payload)
        with self.assertRaises(ResearchError):
            classifier_input(self.pack, "x" * 5000, 1000)

    def test_command_adapter_is_a_real_json_roundtrip(self):
        code = (
            "import json,sys; data=json.load(sys.stdin); assert data['source_pack']['commit']; print("
            + repr(json.dumps(answer()))
            + ")"
        )
        result = classify(self.pack, "printing", command=[sys.executable, "-c", code])
        self.assertEqual(result["assessment"]["disposition"], "study")
        self.assertEqual(result["provider"]["adapter"], "command")

    def test_model_nan_and_boolean_confidence_are_rejected(self):
        for score in (float("nan"), True):
            result = answer()
            result["confidence"] = score
            with self.assertRaises(ResearchError):
                validate_result(result, self.pack)

    def test_report_escapes_untrusted_markup(self):
        result = {
            "schema": "repo-research/classification-v1",
            "repository": "maker/paper",
            "commit": COMMIT,
            "assessment": answer(),
            "limitations": "static only",
        }
        result["assessment"]["summary"] = "<script>alert(1)</script> [click](javascript:bad)"
        text = report_markdown(result)
        self.assertNotIn("<script>", text)
        self.assertIn("\\[click\\]", text)


if __name__ == "__main__":
    unittest.main()
