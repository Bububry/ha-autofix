"""On a real Home Assistant: code that fails today works after fixing.

Also checks every rename in every pack, so a wrong data pull request fails CI.
"""

import asyncio
import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

try:
    from homeassistant import config_entries
    from homeassistant.const import __version__ as HA_VERSION
except ImportError:
    config_entries = None

from ha_autofix.engine import find_files, run
from ha_autofix.rules import Options, all_rules
from ha_autofix.rules.renames import Rename

CASES = Path(__file__).parent.parent / "cases"


def version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split(".")[:2])


@unittest.skipIf(config_entries is None, "Home Assistant is not installed")
class BrokenToday(unittest.TestCase):
    counter = 0

    def load(self, case: str, fix: bool):
        """Import a test case's code, before or after fixing it."""
        BrokenToday.counter += 1
        name = f"broken_sample_{self.counter}"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / f"{name}.py"
            path.write_bytes((CASES / case / "before.py").read_bytes())
            if fix:
                result = run(path, find_files(path), all_rules(), Options())
                self.assertEqual(result.errors, [])
                path.write_bytes(result.updated[path.name])
            sys.path.insert(0, temp)
            try:
                return importlib.import_module(name)
            finally:
                sys.path.remove(temp)

    def test_removed_names_load_again(self):
        with self.assertRaises(ImportError):
            self.load("removed-names", fix=False)
        entity = self.load("removed-names", fix=True).OldSensor()
        self.assertEqual(entity.device_class, "temperature")
        self.assertEqual(entity.native_unit_of_measurement, "°C")
        self.assertEqual(entity.units, ["%", "km"])

    def test_options_flow_opens_again(self):
        entry = SimpleNamespace(entry_id="x", options={"a": 1}, data={})
        with self.assertRaises(AttributeError):
            self.load("options-flow", fix=False).Handler(entry)
        flow = self.load("options-flow", fix=True).Handler(entry)
        self.assertEqual(flow.options, {"a": 1})
        flow.handler = entry.entry_id
        lookup = {"async_get_entry": lambda _: entry}
        lookup["async_get_known_entry"] = lookup["async_get_entry"]
        flow.hass = SimpleNamespace(config_entries=SimpleNamespace(**lookup))
        self.assertIs(flow.config_entry, entry)

    def test_platforms_are_forwarded(self):
        manager = config_entries.ConfigEntries
        self.assertFalse(hasattr(manager, "async_forward_entry_setup"))
        forwarded = []

        async def setups(entry, platforms):
            forwarded.append(list(platforms))

        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_forward_entry_setups=setups)
        )
        module = self.load("forward-entry-setup", fix=True)
        self.assertTrue(asyncio.run(module.async_setup_entry(hass, None)))
        platforms = ["sensor", "switch"]
        self.assertEqual(forwarded, [platforms, ["light"], platforms, ["fan"]])

    def test_every_pack_entry_matches_this_release(self):
        installed, problems = version(HA_VERSION), []
        for rule in all_rules():
            if not isinstance(rule, Rename):
                continue
            for entry in rule.entries:
                if entry.new and version(entry.needs_ha or "0.0") <= installed:
                    module, _, dotted = entry.new.partition(":")
                    if self.exists(module, dotted) is False:
                        problems.append(f"missing: {entry.new}")
                if rule.pack == "broken-today" and version(entry.removed_in) <= (
                    installed
                ):
                    if self.exists(entry.old_module, entry.old_name):
                        problems.append(f"not removed: {entry.old}")
        self.assertEqual(problems, [])

    def exists(self, module: str, dotted: str) -> bool | None:
        """None when the module needs a library that isn't installed."""
        try:
            value = importlib.import_module(module)
        except ImportError:
            return None
        for part in dotted.split("."):
            if not hasattr(value, part):
                return False
            value = getattr(value, part)
        return True


if __name__ == "__main__":
    unittest.main()
