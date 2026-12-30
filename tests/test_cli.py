"""Command line behaviour: exit codes, what gets written, hacs.json, report."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ha_autofix.cli import main

CODE = (
    "from homeassistant.const import CONCENTRATION_PARTS_PER_MILLION\n\n"
    "UNIT = CONCENTRATION_PARTS_PER_MILLION\n"
)
BOM = b"\xef\xbb\xbf"


class CommandLine(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "custom_components" / "demo" / "sensor.py"
        self.file.parent.mkdir(parents=True)
        # Windows line endings and a byte order mark must survive.
        self.file.write_bytes(BOM + CODE.replace("\n", "\r\n").encode())
        self.hacs = self.root / "hacs.json"
        self.hacs.write_text('{"name": "Demo", "homeassistant": "2025.1.0"}\n')

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = main([str(self.root), *args])
        return code, out.getvalue()

    def test_preview_changes_nothing(self):
        before = self.file.read_bytes()
        code, out = self.cli()
        self.assertEqual(code, 0)
        self.assertIn("Nothing written yet", out)
        self.assertEqual(self.file.read_bytes(), before)

    def test_check_fails_until_fixed(self):
        self.assertEqual(self.cli("--check")[0], 1)
        self.cli("--write")
        self.assertEqual(self.cli("--check")[0], 0)

    def test_write_keeps_bom_and_line_endings(self):
        self.cli("--write")
        data = self.file.read_bytes()
        self.assertTrue(data.startswith(BOM))
        self.assertIn(b"UnitOfRatio.PARTS_PER_MILLION\r\n", data)
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))

    def test_minimum_version_and_report(self):
        report = self.root / "pr.md"
        self.cli("--write", "--bump-min-version", "--report", str(report))
        self.assertEqual(json.loads(self.hacs.read_text())["homeassistant"], "2026.7.0")
        self.assertIn("2026.7", report.read_text(encoding="utf-8"))

    def test_unparseable_file_is_skipped(self):
        (self.file.parent / "broken.py").write_text("def (:\n")
        code, out = self.cli("--write")
        self.assertEqual(code, 2)
        self.assertIn("could not parse", out)
        self.assertIn(b"UnitOfRatio", self.file.read_bytes())


if __name__ == "__main__":
    unittest.main()
