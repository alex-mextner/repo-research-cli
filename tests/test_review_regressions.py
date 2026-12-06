import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from repo_research.classify import classifier_input, classify_api, validate_evidence
from repo_research.cli import main
from repo_research.common import ResearchError, markdown_text, source_lines
from repo_research.report import report_markdown


class ReviewRegressions(unittest.TestCase):
    def test_zero_numbers_are_visible_and_short_padded_quotes_fail(self):
        self.assertEqual(markdown_text(0), "0")
        self.assertEqual(markdown_text(0.0), "0.0")
        file = {"content": "alpha beta evidence\n" * 41}
        entry = {
            "path": "main.py",
            "line_start": 1,
            "line_end": 40,
            "quote": "alpha beta evidence",
            "reason": "Evidence.",
        }
        validate_evidence(entry, {"main.py": file})
        with self.assertRaisesRegex(ResearchError, "40 source lines"):
            validate_evidence({**entry, "line_end": 41}, {"main.py": file})
        with self.assertRaisesRegex(ResearchError, "8 normalized"):
            validate_evidence({**entry, "quote": "a       b"}, {"main.py": file})

    def test_provider_choice_must_be_an_object(self):
        for choice in (None, "text"):
            response = Mock()
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            response.read.return_value = json.dumps({"choices": [choice]}).encode()
            opener = Mock()
            opener.open.return_value = response
            with (
                patch.dict(os.environ, {"CLASSIFIER_TEST_KEY": "fixture"}),
                patch("repo_research.classify.urllib.request.build_opener", return_value=opener),
                self.assertRaisesRegex(ResearchError, "no valid JSON classification"),
            ):
                classify_api(
                    b"{}",
                    endpoint="https://example.com/chat",
                    model="fixture/model",
                    key_env="CLASSIFIER_TEST_KEY",
                    timeout=1,
                    max_output_tokens=64,
                )

    def test_citations_and_payload_use_lf_lines_not_unicode_separators(self):
        content = "first\u2028same line\f\nsecond useful line\n"
        self.assertEqual(len(source_lines(content)), 2)
        file = {"path": "main.py", "content": content}
        validate_evidence(
            {
                "path": "main.py",
                "line_start": 2,
                "line_end": 2,
                "quote": "second useful line",
                "reason": "Evidence.",
            },
            {"main.py": file},
        )
        payload = json.loads(
            classifier_input({"schema": "repo-research/pack-v1", "files": [file]}, "brief", 10000)
        )
        self.assertIn(
            "2: second useful line", payload["source_pack"]["files"][0]["numbered_content"]
        )
        self.assertNotIn("content", payload["source_pack"]["files"][0])

    def test_model_output_budget_error_precedes_invalid_json_error(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = json.dumps(
            {"choices": [{"message": {"content": "{"}, "finish_reason": "length"}]}
        ).encode()
        opener = Mock()
        opener.open.return_value = response
        with (
            patch.dict(os.environ, {"CLASSIFIER_TEST_KEY": "fixture"}),
            patch("repo_research.classify.urllib.request.build_opener", return_value=opener),
            self.assertRaisesRegex(ResearchError, "max-output-tokens"),
        ):
            classify_api(
                b"{}",
                endpoint="https://example.com/chat",
                model="fixture/model",
                key_env="CLASSIFIER_TEST_KEY",
                timeout=1,
                max_output_tokens=64,
            )

    def test_non_object_input_has_documented_exit_code(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.json"
            source.write_text("[]")
            output = Path(directory) / "output.md"
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                code = main(["report", str(source), "--output", str(output)])
            self.assertEqual(code, 2)
            self.assertNotIn("Traceback", errors.getvalue())

    def test_license_warning_remains_visible_in_assessment_report(self):
        report = report_markdown(
            {
                "schema": "repo-research/classification-v1",
                "repository": "maker/repo",
                "commit": "a" * 40,
                "limitations": "Static only.",
                "assessment": {
                    "disposition": "study",
                    "summary": "Useful evidence.",
                    "evidence": [],
                    "unknowns": [],
                    "license_assessment": "No license file observed.",
                },
            }
        )
        self.assertIn("No license file observed.", report)


if __name__ == "__main__":
    unittest.main()
