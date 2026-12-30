"""Prove the temperature rewrite on a real Home Assistant.

Entities are built from the original and the fixed code, and must report the
same state. CI runs this on the last release before the rename and on a new one.

    pip install homeassistant
    python -m unittest discover -s tests/behaviour -t .
"""

import importlib
import logging
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

try:
    from homeassistant.components.climate import ClimateEntity
    from homeassistant.const import __version__ as HA_VERSION
    from homeassistant.util.unit_system import METRIC_SYSTEM
except ImportError:  # the normal test run does not need Home Assistant
    ClimateEntity = None

from ha_autofix.engine import find_files, run
from ha_autofix.rules import Options, all_rules

SAMPLE = {
    "base.py": """
from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import UnitOfTemperature


class Base(ClimateEntity):
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_mode = HVACMode.HEAT
    _attr_hvac_modes = [HVACMode.HEAT]
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE

    def __init__(self):
        self.reading = 18.5
        self._attr_target_temperature = 20.0

    def change(self):
        self.reading = 25.0
        self._attr_target_temperature = 22.0
""",
    "climate.py": """
from functools import cached_property

from homeassistant.components.climate import ClimateEntityFeature

from .base import Base


class UsesProperty(Base):
    @property
    def current_temperature(self):
        return self.reading


class UsesCachedProperty(Base):
    @cached_property
    def current_temperature(self):
        return 19.0


class UsesAttributes(Base):
    def change(self):
        super().change()
        self._attr_current_temperature = self.target_temperature + 1


class UsesStringNames(Base):
    def bind(self, attribute, value):
        setattr(self, attribute, value)

    def change(self):
        super().change()
        self.bind("_attr_current_temperature", 30.0)


class UsesRange(Base):
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
    _attr_target_temperature_low = 17.0

    @property
    def target_temperature_high(self):
        return self.reading + 3
""",
    "water_heater.py": """
from homeassistant.components.water_heater import (
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.const import UnitOfTemperature


class Tank(WaterHeaterEntity):
    _attr_supported_features = WaterHeaterEntityFeature(0)

    def __init__(self):
        self.water = 55.0
        self._attr_temperature_unit = UnitOfTemperature.CELSIUS
        self._attr_target_temperature = 60.0

    @property
    def current_temperature(self):
        return self.water

    def change(self):
        self.water = 40.0
        self._attr_target_temperature = 45.0
""",
}
ENTITIES = {
    "climate": [
        "UsesProperty",
        "UsesCachedProperty",
        "UsesAttributes",
        "UsesStringNames",
        "UsesRange",
    ],
    "water_heater": ["Tank"],
}


class Deprecations(logging.Handler):
    def __init__(self):
        super().__init__()
        self.messages = []

    def emit(self, record):
        message = record.getMessage()
        if "deprecat" in message:
            self.messages.append(message)


@unittest.skipIf(ClimateEntity is None, "Home Assistant is not installed")
class RealHomeAssistant(unittest.TestCase):
    counter = 0

    def states(self, fix=None):
        """Build every entity; return its states and any deprecation warnings."""
        RealHomeAssistant.counter += 1
        package = f"sample{self.counter}"
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / package
            folder.mkdir()
            (folder / "__init__.py").write_text("")
            for name, code in SAMPLE.items():
                (folder / name).write_text(code)
            if fix is not None:
                root = Path(temp)
                result = run(root, find_files(root), all_rules(), fix)
                self.assertEqual(result.errors, [])
                self.assertTrue(result.changed)
                for rel in result.changed:
                    (root / rel).write_bytes(result.updated[rel])

            handler = Deprecations()
            logging.getLogger().addHandler(handler)
            sys.path.insert(0, temp)
            try:
                return self._read(package), handler.messages
            finally:
                sys.path.remove(temp)
                logging.getLogger().removeHandler(handler)

    def _read(self, package):
        hass = SimpleNamespace(config=SimpleNamespace(units=METRIC_SYSTEM))
        states = {}
        for module, names in ENTITIES.items():
            loaded = importlib.import_module(f"{package}.{module}")
            for name in names:
                entity = getattr(loaded, name)()
                entity.hass = hass
                first = dict(entity.state_attributes)
                entity.change()
                states[name] = (first, dict(entity.state_attributes))
        return states

    def test_fixed_code_behaves_like_the_original(self):
        original, _ = self.states()
        fixed, warnings = self.states(Options())
        self.assertEqual(fixed, original)
        self.assertEqual(warnings, [])
        self.assertEqual(original["UsesProperty"][1]["current_temperature"], 25.0)
        self.assertEqual(original["UsesStringNames"][1]["current_temperature"], 30.0)

    def test_original_really_is_deprecated_on_new_releases(self):
        if tuple(int(p) for p in HA_VERSION.split(".")[:2]) < (2026, 11):
            self.skipTest("the rename arrived in 2026.11")
        original, warnings = self.states()
        self.assertTrue(warnings, "the sample should trigger warnings")
        modern, after = self.states(Options(modern=True))
        self.assertEqual(modern, original)
        self.assertEqual(after, [])

    def test_plain_rename_would_break_old_releases(self):
        if tuple(int(p) for p in HA_VERSION.split(".")[:2]) >= (2026, 11):
            self.skipTest("only old releases are affected")
        with self.assertRaises(AttributeError):  # why the aliases are the default
            self.states(Options(modern=True))


if __name__ == "__main__":
    unittest.main()
