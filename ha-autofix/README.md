# ha-autofix

**Fix Home Assistant integration code that broke, or is about to.**

`ha-autofix` rewrites custom integration code that uses things Home Assistant
has removed or is removing, and shows you a diff to review. It doesn't guess:
when a change isn't clearly safe, it tells you instead of making it.

## Integration stopped loading?

If your log shows something like one of these, this tool can probably fix it:

```text
ImportError: cannot import name 'TEMP_CELSIUS' from 'homeassistant.const'
ImportError: cannot import name 'SUPPORT_SET_SPEED' from 'homeassistant.components.fan'
AttributeError: property 'config_entry' of '...OptionsFlowHandler' object has no setter
AttributeError: 'ConfigEntries' object has no attribute 'async_forward_entry_setup'
ModuleNotFoundError: No module named 'async_timeout'
```

You don't need to be a developer:

1. Back up your Home Assistant.
2. Copy the broken integration's folder from `config/custom_components/` to your
   computer (the Samba or File editor add-ons can do this).
3. Install [Python](https://www.python.org/downloads/) 3.11 or newer, then run the
   commands below on that folder.
4. Copy the folder back and restart Home Assistant.

## Use it

```bash
pip install git+https://github.com/YOUR_USERNAME/ha-autofix
ha-autofix path/to/the-integration           # preview
ha-autofix path/to/the-integration --write   # apply
```

No dependencies. If it can't read a file, try the newest Python.

```diff
-from homeassistant.const import TEMP_CELSIUS
+from homeassistant.const import UnitOfTemperature
 ...
-    _attr_native_unit_of_measurement = TEMP_CELSIUS
+    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
```

## What it handles

**Broken today** (`--pack broken-today`): 359 removed constants from Home
Assistant's own deprecation records (units, device classes, feature flags,
states), options flows that assign `self.config_entry`,
`async_forward_entry_setup`, and `async_timeout`.

**Before 2027 breaks it** (`--pack 2027`):

| Rule | Stops working | What happens |
| --- | --- | --- |
| `climate-enum` | 2027.2 | fixed |
| `connection-class` | 2027.5 | fixed |
| `tracker-imports` | 2027.6 | fixed |
| `tracker-attributes` | 2027.7 | reported |
| `unit-constants` | 2027.8 | fixed |
| `device-lookup` | 2027.8 | fixed when safe, else reported |
| `device-update-params`, `via-device` | 2027.8 | reported |
| `device-registry-devices` | 2027.9 | fixed when safe, else reported |
| `default-device-info` | 2027.9 | reported |
| `device-config-entries` | 2027.10 | fixed when safe, else reported |
| `native-temperature` | 2027.11 | fixed (climate and water heater) |
| `const-attributes` | 2027.12 | fixed |

`ha-autofix --list-rules` shows every rule.

## Safe by default

- **Older Home Assistant keeps working.** Temperature renames keep the old names
  as aliases. Use `--modern` for a plain rename once you require 2026.11.
- **Fallbacks are left alone.** Code inside `try/except ImportError` or a version
  check is there on purpose.
- **Nothing broken gets saved.** Every changed file is compiled first.
- **You stay in charge.** Uncertain cases are marked `YOU` and not edited.
- Put `# ha-autofix: ignore` on a line to silence it.

## Options

| Option | What it does |
| --- | --- |
| `--write` | Change the files (without it you only get a preview) |
| `--check` | Exit 1 if anything can be fixed, for CI |
| `--modern` | Rename without aliases for older releases |
| `--bump-min-version` | Raise `hacs.json` if a fix needs a newer release |
| `--report pr.md` | Write a pull request description |
| `--pack` / `--only` / `--skip` | Pick packs or rules by name |

## How it's tested

- Sample integrations fail to load, or warn, on a real Home Assistant before the
  fix and work after it.
- Every replacement in every pack is checked against real Home Assistant in CI.
- Run on 250 random integrations from HACS: no crashes and no new lint errors.

## Run it in CI

```yaml
- uses: actions/checkout@v4
- uses: YOUR_USERNAME/ha-autofix@main
```

## Contribute

Home Assistant changes every month, so there is always something to add. A whole
new category ("pack") is one text file. You don't need a Home Assistant setup.
[CONTRIBUTING.md](CONTRIBUTING.md) has five ways in, from "paste the code we
missed" to writing a rule.

## Honest notes

Not affiliated with Home Assistant or the Open Home Foundation. The first version
was written with AI help, so read the diff before you merge it, as you should
with any tool. MIT licensed.
