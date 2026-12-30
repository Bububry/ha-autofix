"""Create a new rule and its test case:  python scripts/new_rule.py my-rule"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
RULE = '''"""TODO: what Home Assistant is changing, with a link to the notice."""

from __future__ import annotations

import ast
from collections.abc import Iterator

from . import Finding, Project, Rule, register


@register
class {cls}(Rule):
    id = "{rule}"
    summary = "TODO: one line"
    removed_in = "2027.1"  # release where the old code stops working
    needs_ha = None  # oldest release the fixed code runs on
    covers = ()  # e.g. ("homeassistant.helpers.x.old_function",)

    def check(self, project: Project, options) -> Iterator[Finding]:
        for module in project.modules:
            for node in module.nodes:
                if not isinstance(node, ast.Call) or module.guarded(node):
                    continue  # guarded = a fallback for old releases
                if module.resolve(node.func) != "homeassistant.helpers.todo.{fn}":
                    continue
                edit = module.replace(node.func, "new_name")
                yield self.finding(module, node.lineno, "old → new", [edit])
'''


def main() -> None:
    if len(sys.argv) != 2 or not re.fullmatch(r"[a-z]+(-[a-z]+)*", sys.argv[1]):
        sys.exit("Usage: python scripts/new_rule.py my-rule-name")
    rule = sys.argv[1]
    fn = rule.replace("-", "_")
    cls = "".join(part.title() for part in rule.split("-"))
    target = ROOT / "ha_autofix" / "rules" / f"{fn}.py"
    case = ROOT / "tests" / "cases" / rule
    if target.exists() or case.exists():
        sys.exit(f"{rule} already exists.")
    target.write_text(RULE.format(rule=rule, cls=cls, fn=fn), encoding="utf-8")
    case.mkdir(parents=True)
    header = f"from homeassistant.helpers.todo import {fn}\n\n"
    (case / "before.py").write_text(f"{header}{fn}()\n", encoding="utf-8")
    (case / "after.py").write_text(f"{header}new_name()\n", encoding="utf-8")
    print(f"Created {target.relative_to(ROOT)} and {case.relative_to(ROOT)}/")
    print("Now edit both, then run: python -m unittest")


if __name__ == "__main__":
    main()
