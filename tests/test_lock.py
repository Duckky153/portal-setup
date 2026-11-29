"""Every locked file still matches its fingerprint (lock.json)."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import lock  # noqa: E402


class Lock(unittest.TestCase):
    def test_locked_files_unchanged(self):
        self.assertEqual(lock.check(), 0)


if __name__ == "__main__":
    unittest.main()
