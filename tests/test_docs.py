"""The public docs carry no unfilled placeholder."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Docs(unittest.TestCase):
    def test_no_placeholder_left(self):
        for name in ("README.md", "DECISIONS.md", "HOW-IT-WAS-BUILT.md", "CHANGES.md", "docs/EXPLAIN.md"):
            self.assertNotIn("\u27e6", (ROOT / name).read_text(), name)


if __name__ == "__main__":
    unittest.main()
