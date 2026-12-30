"""Every pack file is well formed, so typos get a clear message right away."""

import re
import tomllib
import unittest
from pathlib import Path

PACKS = Path(__file__).parent.parent / "ha_autofix" / "packs"
KEYS = {"rule", "old", "new", "literal", "also", "removed_in", "needs_ha"}
NAME = re.compile(r"^[\w.]+:[\w.]+$")
VERSION = re.compile(r"^20\d\d\.\d{1,2}$")


class Packs(unittest.TestCase):
    def test_pack_files(self):
        seen = {}
        for path in sorted(PACKS.glob("*.toml")):
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            self.assertIn("name", data.get("pack", {}), f"{path.name}: [pack] name")
            for block in data.get("rename", []):
                where = f"{path.name}: {block.get('old', block)}"
                self.assertLessEqual(set(block), KEYS, f"unknown key in {where}")
                self.assertIn(block.get("rule"), data.get("rules", {}), where)
                self.assertRegex(block.get("old", ""), NAME, where)
                self.assertNotEqual("new" in block, "literal" in block, where)
                if "new" in block:
                    self.assertRegex(block["new"], NAME, where)
                self.assertRegex(block.get("removed_in", ""), VERSION, where)
                module, _, name = block["old"].partition(":")
                for source in [module, *block.get("also", [])]:
                    key = f"{source}:{name}"
                    self.assertNotIn(key, seen, f"{where} is also in {seen.get(key)}")
                    seen[key] = path.name


if __name__ == "__main__":
    unittest.main()
