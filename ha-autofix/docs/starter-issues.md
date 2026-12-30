# Starter issues

Real gaps. `python scripts/create_starter_issues.py` opens each one as a GitHub
issue.

## Fix hass.components and hass.helpers access (broken today)
Both attributes were removed, so `hass.components.x.y()` fails. Rewrite it to
import the function from `homeassistant.components.x`, or report it when the
import isn't obvious. Add a rule in the `broken-today` pack.

## Report removed light color temperature names (broken today)
`ATTR_COLOR_TEMP` used mireds and `ATTR_COLOR_TEMP_KELVIN` uses kelvin, so this
is not a rename. Add a report-only rule that explains the conversion, and do the
same for `SUPPORT_BRIGHTNESS`, which became color modes.

## A "paste your file" web page
The tool is pure Python, so it can run in the browser with Pyodide on GitHub
Pages. People who can't install Python could drop in a file and get the diff.

## Publish to PyPI
So that `pip install ha-autofix` works. Add a release workflow that uses PyPI
trusted publishing.

## Rename the water heater TEMPERATURE state attribute (2027.3)
Data only. Add to `ha_autofix/packs/deprecations-2027.toml`:
`WaterHeaterStateAttribute.TEMPERATURE` → `TARGET_TEMPERATURE`
(see `components/water_heater/const.py` in Home Assistant core). Set `needs_ha`
to the first release that has the new member, and add a case in `tests/cases/`.

## Move device tracker LATITUDE and LONGITUDE to EntityStateAttribute (2027.2)
`TrackerEntityStateAttribute.LATITUDE` moves to a different enum
(`components/device_tracker/const.py`). The rename engine only renames members
inside one enum, so extend `rules/renames.py` to swap the class too.

## Rename InfraredEntity to InfraredEmitterEntity (2027.6)
Data only: one block in a pack plus a test case
(`components/infrared/entity.py`).

## Replace ATTR_MULTI_PRESS_COUNT (2027.5)
Data only: it becomes `EventEntityStateAttribute.PRESS_COUNT`
(`components/event/const.py`). Check which release added the enum.

## Run the tests on Windows
Add `windows-latest` to the unit test matrix in `.github/workflows/tests.yml`
and fix whatever breaks, for example line endings or path separators.

## Report uses of show_advanced_options (2027.6)
Add a report-only rule: config flows that read `self.show_advanced_options`
should use a section instead (`data_entry_flow.py`).

## Fix default_name, default_model and default_manufacturer (2027.9)
Today `rules/needs_a_person.py` only reports these. Turn it into a fixer that
renames the keyword. Read the device registry notice first: `default_` only set
a value when none existed, so say when the plain keyword is not equivalent.

## Replace helpers.sun.get_astral_location (2027.7)
See `helpers/sun.py` in core for the replacement functions. Fix the simple
calls and report the rest.

## Handle UNDEFINED and UndefinedType (2027.12)
See `helpers/typing.py` in core. Older releases lack the new name, so set
`needs_ha` and leave `try/except ImportError` fallbacks alone.

## Let --modern remove old-name aliases
After a maintainer requires 2026.11, `--modern` should delete the compatibility
block that ha-autofix added earlier and rename leftover `self.` reads. Today
`rules/native_temperature.py` skips anything that already uses `native_` names.

## Auto-fix via_device where it is safe (2027.8)
When `hass` and the config entry are in scope, `via_device=X` can become
`via_device_id=dr.async_get_device_id_by_identifier(...)`. That call raises if
the parent device does not exist yet, so only fix code where it must exist.
