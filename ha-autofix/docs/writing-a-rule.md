# Writing a rule

Most Home Assistant changes are renames. Those need no Python: add a block to a
pack in `ha_autofix/packs/`, or a new pack file. `removed-names.toml` is
generated, so don't edit that one. For anything else:

1. `python scripts/new_rule.py my-rule`
2. Put realistic code in `tests/cases/my-rule/before.py` and the result you want
   in `after.py`.
3. Edit `ha_autofix/rules/my_rule.py` until `python -m unittest` passes.
4. Set `pack = "broken-today"` if the old code already fails.
5. Open a pull request with a link to the Home Assistant notice.

Files in `rules/` are found automatically. There is no list to update.

## What a rule can use

`project.modules` is every parsed file. Each module has:

| Call | Gives you |
| --- | --- |
| `module.nodes` | every `ast` node, each with `.parent` |
| `module.resolve(expr)` | `dr.async_get` → `homeassistant.helpers.device_registry.async_get` |
| `module.guarded(node)` | True inside version checks and `ImportError` fallbacks |
| `module.replace(node, text)` | an edit that replaces one node |
| `module.rename_attr(node, new)` | an edit that renames `.old` in `x.old` |
| `module.delete_lines(first, last)` | an edit that removes lines |

`project.classes` is the class hierarchy (`.ancestors()`, `.platforms()`).
`ha_autofix.devices` has `is_registry()` and `device_entry()`.

`yield self.finding(module, line, message, edits)`: with edits it gets fixed,
without them it is listed for a person.

## Staying safe

- A method name proves nothing: API clients have `async_get_device` too. Show the
  object's type before editing.
- Ask whether the new code runs on older releases. If not, set `needs_ha`. Check
  by reading the file at a release tag on GitHub, for example
  `home-assistant/core/blob/2026.7.0/homeassistant/const.py`.
- Always include a case that must **not** change.
