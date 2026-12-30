"""Every folder in tests/cases is a test. You add one without writing any code.

    before.py   the code as integrations write it today (or a before/ folder)
    after.py    what it should become. Leave it out if nothing should change.
    case.toml   optional: modern = true, manual = ["rule-id"], needs_ha = "2026.8"
"""

import tempfile
import tomllib
import unittest
from pathlib import Path

from ha_autofix.engine import find_files, run
from ha_autofix.rules import Options, all_rules

CASES = Path(__file__).parent / "cases"
DEMO = Path("custom_components/demo")


def load(case: Path, stage: str) -> dict[str, bytes]:
    folder = case / stage
    if folder.is_dir():
        files = sorted(folder.rglob("*.py"))
        return {p.relative_to(folder).as_posix(): p.read_bytes() for p in files}
    single = case / f"{stage}.py"
    return {"entity.py": single.read_bytes()} if single.exists() else {}


def convert(files: dict[str, bytes], options: Options):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for name, data in files.items():
            (root / DEMO / name).parent.mkdir(parents=True, exist_ok=True)
            (root / DEMO / name).write_bytes(data)
        result = run(root, find_files(root), all_rules(), options)
    output = {
        Path(rel).relative_to(DEMO).as_posix(): data
        for rel, data in result.updated.items()
    }
    return result, output


class Cases(unittest.TestCase):
    maxDiff = None


def _make(case: Path):
    def test(self):
        config_file = case / "case.toml"
        config = tomllib.loads(config_file.read_text()) if config_file.exists() else {}
        options = Options(modern=config.get("modern", False))
        before = load(case, "before")
        expected = before | load(case, "after")

        result, output = convert(before, options)

        self.assertEqual(result.errors, [])
        for name, data in expected.items():
            self.assertEqual(output[name].decode(), data.decode(), name)
        flagged = sorted({finding.rule for finding, _ in result.manual})
        self.assertEqual(flagged, sorted(config.get("manual", [])))
        if "needs_ha" in config:
            self.assertIn(config["needs_ha"], [f.needs_ha for f in result.fixed])
        again, _ = convert(output, options)
        self.assertEqual(again.fixed, [], "running twice must change nothing")

    return test


for _case in sorted(path for path in CASES.iterdir() if path.is_dir()):
    setattr(Cases, f"test_{_case.name.replace('-', '_')}", _make(_case))


if __name__ == "__main__":
    unittest.main()
