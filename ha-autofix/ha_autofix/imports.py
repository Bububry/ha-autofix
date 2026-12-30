"""Add and remove names in `from x import ...` lines, keeping their style."""

from __future__ import annotations

import ast

from .project import Edit, Module


def _sort_key(entry: str) -> tuple[int, str]:
    """isort's order-by-type: CONSTANTS, then Classes, then functions."""
    name = entry.split(" ")[0]
    group = 0 if name.isupper() else 1 if name[:1].isupper() else 2
    return group, name


def _entry(alias: ast.alias) -> str:
    return f"{alias.name} as {alias.asname}" if alias.asname else alias.name


def _render(module: Module, indent: str, source: str, entries: list[str]) -> str:
    one_line = f"from {source} import {', '.join(entries)}"
    if len(indent + one_line) <= 88:
        return one_line
    nl = module.newline
    inner = "".join(f"{indent}    {entry},{nl}" for entry in entries)
    return f"from {source} import ({nl}{inner}{indent})"


def add_statement(module: Module, after: ast.stmt, source: str, entries) -> Edit:
    """Insert a new import line directly below `after`, in the same block."""
    indent = module.indent_of(after.lineno)
    text = _render(module, indent, source, sorted(entries, key=_sort_key))
    at = module.line_start(after.end_lineno + 1)
    return Edit(at, at, f"{indent}{text}{module.newline}")


def edit_import(
    module: Module, node: ast.ImportFrom, remove=(), add=()
) -> list[Edit] | None:
    """Drop local names in `remove` and append entries in `add`.

    Returns None if it can't be done without losing a comment.
    """
    keep = [a for a in node.names if (a.asname or a.name) not in remove]
    present = {_entry(a) for a in keep}
    new = sorted({e for e in add if e not in present}, key=_sort_key)
    if not keep and not new:
        return [module.delete_lines(node.lineno, node.end_lineno)]

    one_per_line = (
        node.names[0].lineno > node.lineno
        and node.names[-1].lineno < node.end_lineno
        and len({a.lineno for a in node.names}) == len(node.names)
    )
    if not one_per_line:
        statement = module.src(node)
        if "#" in statement:
            return None
        source = "." * node.level + (node.module or "")
        indent = module.indent_of(node.lineno)
        entries = [_entry(a) for a in keep] + new
        if new:
            entries.sort(key=_sort_key)
        return [module.replace(node, _render(module, indent, source, entries))]

    edits = [
        Edit(module.line_start(a.lineno), module.line_start(a.lineno + 1), "")
        for a in node.names
        if a not in keep
    ]
    indent = module.indent_of(node.names[0].lineno)
    inserts: dict[int, list[str]] = {}
    for entry in new:
        line = next(
            (a.lineno for a in keep if _sort_key(_entry(a)) > _sort_key(entry)),
            node.end_lineno,
        )
        inserts.setdefault(line, []).append(entry)
    for line, entries in inserts.items():
        at = module.line_start(line)
        text = "".join(f"{indent}{e},{module.newline}" for e in entries)
        edits.append(Edit(at, at, text))
    # Appending after a last name that had no trailing comma needs one.
    last = node.names[-1]
    if node.end_lineno in inserts and last in keep:
        _, end = module.span(last)
        if not module.data[end:].lstrip(b" \t").startswith(b","):
            edits.append(Edit(end, end, ","))
    return edits
