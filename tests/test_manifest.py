import tempfile
import unittest
from pathlib import Path

from manifest import (
    Entry,
    ManifestError,
    build_entries,
    hash_file,
    parse,
    render,
    verify,
)

HELLO_SHA256 = "5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03"


class TempTreeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class HashFileTest(TempTreeTest):
    def test_known_digest(self):
        path = self.write("a.txt", b"hello\n")
        digest, size = hash_file(path, chunk_size=2)
        self.assertEqual(digest, HELLO_SHA256)
        self.assertEqual(size, 6)


class BuildEntriesTest(TempTreeTest):
    def test_sorted_relative_paths(self):
        self.write("b.txt", b"two")
        self.write("nested/a.txt", b"one")
        entries = build_entries(self.root)
        self.assertEqual([entry.path for entry in entries], ["b.txt", "nested/a.txt"])
        self.assertEqual(entries[0].size, 3)

    def test_hidden_skipped_by_default(self):
        self.write(".cache/blob", b"x")
        self.write("keep.txt", b"y")
        self.assertEqual([e.path for e in build_entries(self.root)], ["keep.txt"])
        included = build_entries(self.root, include_hidden=True)
        self.assertEqual([e.path for e in included], [".cache/blob", "keep.txt"])

    def test_missing_root_raises(self):
        with self.assertRaises(ManifestError):
            build_entries(self.root / "nope")


class ParseTest(unittest.TestCase):
    def test_roundtrip_render_parse(self):
        entries = [Entry(path="a.txt", size=6, digest=HELLO_SHA256)]
        parsed = parse(render(entries, root_name="src"))
        self.assertEqual(parsed, entries)

    def test_rejects_short_digest(self):
        with self.assertRaises(ManifestError):
            parse("abc  6  a.txt\n")

    def test_rejects_unsafe_path(self):
        line = f"{HELLO_SHA256}  6  ../escape.txt\n"
        with self.assertRaises(ManifestError):
            parse(line)

    def test_rejects_bad_size(self):
        line = f"{HELLO_SHA256}  six  a.txt\n"
        with self.assertRaises(ManifestError):
            parse(line)


class VerifyTest(TempTreeTest):
    def test_clean_tree_matches(self):
        self.write("a.txt", b"hello\n")
        entries = build_entries(self.root)
        report = verify(self.root, entries)
        self.assertTrue(report.ok)
        self.assertEqual(report.matched, 1)

    def test_tampered_file_reported(self):
        path = self.write("a.txt", b"hello\n")
        entries = build_entries(self.root)
        path.write_bytes(b"changed\n")
        report = verify(self.root, entries)
        self.assertFalse(report.ok)
        self.assertEqual(report.mismatched, ["a.txt"])

    def test_missing_file_reported(self):
        path = self.write("a.txt", b"hello\n")
        entries = build_entries(self.root)
        path.unlink()
        report = verify(self.root, entries)
        self.assertEqual(report.missing, ["a.txt"])

    def test_strict_extra_reports_unlisted(self):
        self.write("a.txt", b"hello\n")
        entries = build_entries(self.root)
        self.write("late.txt", b"new")
        self.assertTrue(verify(self.root, entries).ok)
        report = verify(self.root, entries, strict_extra=True)
        self.assertEqual(report.extra, ["late.txt"])


if __name__ == "__main__":
    unittest.main()
