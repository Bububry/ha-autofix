# Contributing

Thanks for helping. You do **not** need a Home Assistant setup.

## Set up (about a minute)

```bash
git clone https://github.com/YOUR_USERNAME/ha-autofix
cd ha-autofix
python -m unittest                              # nothing to install
python -m ha_autofix path/to/any/integration    # try it
```

Or choose **Code → Codespaces** on GitHub and do it all in the browser.

## Pick your way in

**1. Report a miss or a bad fix (no code).**
Open an issue and paste the lines. A bad fix is the most important thing to hear.

**2. Add a test case (copy and paste).**
Make `tests/cases/your-case/` with `before.py` (the code) and `after.py` (what it
should become). The test runner finds it by itself. A failing case that shows a
bug is a welcome pull request on its own.

**3. Add a rename (a few lines, no Python).**
If Home Assistant renamed or moved a name, add a block to a file in
`ha_autofix/packs/`:

```toml
[[rename]]
rule = "unit-constants"
old = "homeassistant.const:CONCENTRATION_PARTS_PER_MILLION"
new = "homeassistant.const:UnitOfRatio.PARTS_PER_MILLION"
removed_in = "2027.8"
needs_ha = "2026.7"
```

**4. Add a whole pack (one file, no Python).**
A pack is a group of renames. Make `ha_autofix/packs/your-pack.toml`; it is
loaded and checked automatically:

```toml
[pack]
name = "your-pack"

[rules]
my-renames = "One line saying what this group fixes"

[[rename]]
rule = "my-renames"
old = "some.module:OLD_NAME"
new = "some.module:NewName.MEMBER"
removed_in = "2028.1"
```

CI checks that every `new` name exists in real Home Assistant.

**5. Write a rule (one file).**
Run `python scripts/new_rule.py my-rule`. It creates the rule and its test case.
Then read [docs/writing-a-rule.md](docs/writing-a-rule.md).

## What to work on

- Issues labelled `good first issue` (ideas in [docs/starter-issues.md](docs/starter-issues.md)).
- An error from your own setup that the tool didn't fix.
- After a Home Assistant release, run `python scripts/build_removed_pack.py`.
- `python scripts/missing_rules.py path/to/home-assistant/core` lists 2027
  deprecations that have no rule yet.

## Rules for rules

1. A wrong fix is worse than no fix. When unsure, report instead of editing.
2. Link the Home Assistant notice or the line in core that deprecates it.
3. Test what should change **and** something that must not.
4. Older releases should keep working. If they can't, set `needs_ha`.

## Pull requests

Small is good: one rule or one bug each. AI tools are fine, but what you send is
yours: run the tests and be able to explain the change. Please don't send bulk or
automated pull requests, here or to other people's projects.
