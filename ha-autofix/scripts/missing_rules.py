"""List Home Assistant deprecations ending in 2027 that no rule covers yet.

    git clone --depth 1 https://github.com/home-assistant/core
    python scripts/missing_rules.py core

Use the Python version that Home Assistant core itself requires.
"""

import ast
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from ha_autofix.rules import all_rules  # noqa: E402

KINDS = {
    "DeprecatedConstant",
    "DeprecatedConstantEnum",
    "DeprecatedAlias",
    "DeferredDeprecatedAlias",
}
VERSION = re.compile(r"2027\.\d+")


def named(tree: ast.Module, module: str):
    """(version, dotted name, line) for deprecated names, functions, members."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(
            node.value, ast.Call
        ):
            kind = ast.unparse(node.value.func).split("[")[0].split(".")[-1]
            match = VERSION.search(ast.unparse(node.value))
            if kind in KINDS and match:
                target = getattr(node, "target", None) or node.targets[0]
                name = ast.unparse(target).removeprefix("_DEPRECATED_")
                yield match.group(), f"{module}.{name}", node.lineno
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for decorator in node.decorator_list:
                text = ast.unparse(decorator)
                if "deprecated" in text and (match := VERSION.search(text)):
                    yield match.group(), f"{module}.{node.name}", node.lineno
        if isinstance(node, ast.ClassDef):  # {"OLD": ("New", "2027.x")} enums
            for child in ast.walk(node):
                if not isinstance(child, ast.Dict):
                    continue
                for key, value in zip(child.keys, child.values):
                    if isinstance(key, ast.Constant) and isinstance(value, ast.Tuple):
                        if match := VERSION.search(ast.unparse(value)):
                            name = f"{module}.{node.name}.{key.value}"
                            yield match.group(), name, key.lineno


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    core = Path(sys.argv[1])
    covered = {name for rule in all_rules() for name in rule.covers}
    missing, warnings = set(), Counter()
    for path in (core / "homeassistant").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if "2027." not in source:
            continue
        relative = path.relative_to(core)
        module = ".".join(relative.with_suffix("").parts).removesuffix(".__init__")
        for version, name, line in named(ast.parse(source), module):
            if name not in covered:
                missing.add((version, name, f"{relative}:{line}"))
        ours = relative.parts[1] == "helpers" or len(relative.parts) == 2
        if ours and (count := len(re.findall(r"breaks_in_ha_version\W+2027", source))):
            warnings[str(relative)] = count

    print(f"{len(missing)} deprecated names without a rule (soonest first):")
    for version, name, where in sorted(
        missing, key=lambda item: int(item[0].split(".")[1])
    ):
        print(f"  {version:8} {name}\n           {where}")
    print("\nOther runtime warnings to check by hand:")
    for where, count in sorted(warnings.items()):
        print(f"  {count:2}  {where}")


if __name__ == "__main__":
    main()
