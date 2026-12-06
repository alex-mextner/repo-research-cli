"""Benign filename parsing regressions for the project-owned CI scanner."""

import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "project_leftover_gate", Path(__file__).parents[1] / "ci/leftover-grep/leftover_grep.py"
)
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


class GatePathTests(unittest.TestCase):
    def test_space_and_unicode_filename_encodings(self):
        self.assertEqual(GATE.diff_file_name("+++ b/folder/my file.py\t"), "folder/my file.py")
        self.assertEqual(GATE.diff_file_name('+++ "b/\\303\\251.py"'), "é.py")
        self.assertEqual(GATE.diff_file_name('+++ "b/é\\tname.py"'), "é\tname.py")

    def test_file_boundaries_keep_line_numbers_and_names(self):
        patch = "\n".join(
            [
                "diff --git a/first.py b/first.py",
                "+++ b/first.py",
                "@@ -0,0 +1,1 @@",
                "+value = 1",
                "diff --git a/second.py b/second.py",
                "+++ b/second.py",
                "@@ -0,0 +3,1 @@",
                "+value = 2",
            ]
        )
        self.assertEqual(
            GATE.parse_diff(patch), [("first.py", 1, "value = 1"), ("second.py", 3, "value = 2")]
        )


if __name__ == "__main__":
    unittest.main()
