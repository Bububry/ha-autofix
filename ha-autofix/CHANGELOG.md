# Changelog

## 0.1.0

First release.

- Fixes code that is broken today: 359 removed names, options flows that assign
  `self.config_entry`, `async_forward_entry_setup` and `async_timeout`.
- Rules are grouped into packs; a new pack is one TOML file.
- Fixes climate and water heater temperature names, keeping older Home Assistant
  releases working.
- Fixes `CONNECTION_CLASS`, concentration units, device tracker imports, device
  `ATTR_*` constants and climate state attribute names.
- Fixes the provably safe cases of the 2027 device registry changes.
- Reports everything that needs a person.
