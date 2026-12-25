"""Tests for duplicate_finder. Run: python3 -m unittest discover -s tests -v"""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from duplicate_finder import find_duplicates, format_dry_run, main  # noqa: E402


class DuplicateFinderTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, rel: str, content: bytes) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_finds_duplicates_recursively(self):
        self.write("notes.txt", b"hello duplicates\n")
        self.write("sub/notes-copy.txt", b"hello duplicates\n")
        self.write("report.md", b"# Report\nsame content\n")
        self.write("report-backup.md", b"# Report\nsame content\n")
        groups = find_duplicates(self.root)
        self.assertEqual(len(groups), 2)
        self.assertTrue(all(len(g.files) == 2 for g in groups))
        total_wasted = sum(g.wasted_bytes for g in groups)
        self.assertEqual(
            total_wasted, len(b"hello duplicates\n") + len(b"# Report\nsame content\n")
        )

    def test_ignores_unique_files(self):
        self.write("a.txt", b"unique a")
        self.write("b.txt", b"unique b, longer")
        self.assertEqual(find_duplicates(self.root), [])

    def test_same_size_different_content_not_duplicate(self):
        self.write("a.txt", b"AAAA")
        self.write("b.txt", b"BBBB")
        self.assertEqual(find_duplicates(self.root), [])

    def test_min_size_filter(self):
        self.write("small-a.txt", b"tiny")
        self.write("small-b.txt", b"tiny")
        self.write("big-a.bin", b"x" * 500)
        self.write("big-b.bin", b"x" * 500)
        groups = find_duplicates(self.root, min_size=100)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].size_bytes, 500)

    def test_json_output_structure(self):
        self.write("a.txt", b"dup content")
        self.write("b.txt", b"dup content")
        out = io.StringIO()
        with redirect_stdout(out):
            code = main([str(self.root), "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["duplicate_groups"], 1)
        self.assertEqual(payload["total_wasted_bytes"], len(b"dup content"))
        group = payload["groups"][0]
        self.assertEqual(len(group["files"]), 2)
        self.assertEqual(len(group["sha256"]), 64)
        self.assertEqual(group["wasted_bytes"], len(b"dup content"))

    def test_delete_dry_run_lists_extras_and_deletes_nothing(self):
        a = self.write("a.txt", b"keep me")
        b = self.write("b.txt", b"keep me")
        c = self.write("c.txt", b"keep me")
        groups = find_duplicates(self.root)
        text = format_dry_run(groups)
        # First copy (sorted) is kept; the other two are listed.
        self.assertNotIn(str(a), text)
        self.assertIn(str(b), text)
        self.assertIn(str(c), text)
        self.assertTrue(a.exists() and b.exists() and c.exists())

    def test_empty_directory(self):
        self.assertEqual(find_duplicates(self.root), [])
        out = io.StringIO()
        with redirect_stdout(out):
            code = main([str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("No duplicate files found.", out.getvalue())

    def test_missing_directory_exit_code(self):
        self.assertEqual(main([str(self.root / "does-not-exist")]), 2)

    def test_symlinks_ignored(self):
        target = self.write("real.txt", b"real content")
        try:
            (self.root / "link.txt").symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not supported here")
        self.assertEqual(find_duplicates(self.root), [])


if __name__ == "__main__":
    unittest.main()
