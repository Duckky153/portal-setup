"""The agent harness's formatting tidy-up."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import agent  # noqa: E402


class Tidy(unittest.TestCase):
    def test_brackets_and_quotes_around_ids_are_stripped(self):
        a = agent.tidy({"tool": "click", "element": "[p2-new]"})
        self.assertEqual(a["element"], "p2-new")
        b = agent.tidy({"tool": "fill", "values": {"[p3-dob]": "03/14/1979", " 'p3-last-name' ": "Quill"}})
        self.assertEqual(b["values"], {"p3-dob": "03/14/1979", "p3-last-name": "Quill"})

    def test_values_themselves_are_untouched(self):
        a = agent.tidy({"tool": "fill", "values": {"p7-primary": "[QKZ1.4]"}})
        self.assertEqual(a["values"]["p7-primary"], "[QKZ1.4]")


if __name__ == "__main__":
    unittest.main()
