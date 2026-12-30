# ha-autofix

**Fix the code Home Assistant is removing in 2027, before it breaks your integration.**

Home Assistant only logs a warning today. During 2027 the old code stops working.
`ha-autofix` rewrites it and shows you a diff to review. It doesn't guess: when a
change isn't clearly safe, it tells you instead of making it.

## Use it

```bash
pip install git+https://github.com/YOUR_USERNAME/ha-autofix
ha-autofix path/to/your-integration           # preview
ha-autofix path/to/your-integration --write   # apply
```

Needs Python 3.11 or newer (ideally the one you develop Home Assistant with).
No dependencies.

```diff
     @property
-    def current_temperature(self) -> float | None:
+    def native_current_temperature(self) -> float | None:
         return self._device.temperature
+
+    # Home Assistant before 2026.11 reads the old names. Delete this
+    # block once 2026.11 is the oldest version you support.
+    current_temperature = native_current_temperature
```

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
| `--only` / `--skip` | Pick rules by name |
| `--list-rules` | Show every rule and its removal date |

## What it handles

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

Missing one? `python scripts/missing_rules.py path/to/core` lists what's left.

## Run it in CI

```yaml
- uses: actions/checkout@v4
- uses: YOUR_USERNAME/ha-autofix@main
```

## Contribute

Home Assistant keeps deprecating things, so there is always a next rule to add.
You don't need a Home Assistant setup. [CONTRIBUTING.md](CONTRIBUTING.md) has
four ways in, from "paste the code we missed" to writing a rule.

## Honest notes

Not affiliated with Home Assistant or the Open Home Foundation. The first version
was written with AI help, so read the diff before you merge it, as you should
with any tool. MIT licensed.
