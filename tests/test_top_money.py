import tempfile
import unittest
from pathlib import Path

from utils.top_money import read_top_money_uuids


class TopMoneyDataTests(unittest.TestCase):
    """Unusable data must never be treated as an empty top 10 (that strips the role)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_unset_setting_is_unusable(self):
        uuids, problem = read_top_money_uuids(None)
        self.assertIsNone(uuids)
        self.assertIn("not set", problem)

    def test_directory_is_unusable(self):
        uuids, problem = read_top_money_uuids(self.dir)
        self.assertIsNone(uuids)
        self.assertIn("not a file", problem)

    def test_missing_file_is_unusable(self):
        uuids, _ = read_top_money_uuids(self.dir / "missing.txt")
        self.assertIsNone(uuids)

    def test_empty_file_is_unusable(self):
        path = self.dir / "top.txt"
        path.write_text("\n  \n", encoding="utf-8")
        uuids, problem = read_top_money_uuids(path)
        self.assertIsNone(uuids)
        self.assertIn("empty", problem)

    def test_reads_first_ten_nonblank_uuids(self):
        path = self.dir / "top.txt"
        path.write_text("\n".join(f" uuid-{i} " for i in range(12)) + "\n\n", encoding="utf-8")
        uuids, problem = read_top_money_uuids(path)
        self.assertIsNone(problem)
        self.assertEqual(uuids, [f"uuid-{i}" for i in range(10)])


if __name__ == "__main__":
    unittest.main()
