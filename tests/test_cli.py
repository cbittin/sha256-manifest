import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from manifest import main


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        (self.root / "a.txt").write_bytes(b"hello\n")
        self.manifest = self.root / "manifest.txt"

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_build_then_verify_clean(self):
        code, _, err = self.run_cli(
            ["build", str(self.root), "--out", str(self.manifest)]
        )
        self.assertEqual(code, 0)
        self.assertIn("wrote 1 entries", err)
        code, out, _ = self.run_cli(
            ["verify", str(self.manifest), "--root", str(self.root)]
        )
        self.assertEqual(code, 0)
        self.assertIn("checked 1 matched 1", out)

    def test_verify_drift_exits_one(self):
        self.run_cli(["build", str(self.root), "--out", str(self.manifest)])
        (self.root / "a.txt").write_bytes(b"tampered\n")
        code, out, _ = self.run_cli(
            ["verify", str(self.manifest), "--root", str(self.root)]
        )
        self.assertEqual(code, 1)
        self.assertIn("mismatched a.txt", out)

    def test_unreadable_manifest_exits_two(self):
        code, _, err = self.run_cli(["verify", str(self.root / "gone.txt")])
        self.assertEqual(code, 2)
        self.assertIn("cannot read manifest", err)

    def test_malformed_manifest_exits_two(self):
        self.manifest.write_text("nonsense line\n", encoding="utf-8")
        code, _, err = self.run_cli(
            ["verify", str(self.manifest), "--root", str(self.root)]
        )
        self.assertEqual(code, 2)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
