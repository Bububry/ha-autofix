"""Rules live in this folder. Add a file, subclass `Rule`, add `@register`.

Every `.py` file here is imported automatically, so there is no list to update.
See docs/writing-a-rule.md.
"""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Iterator
from dataclasses import dataclass

from ..project import Edit, Module, Project

__all__ = ["Edit", "Finding", "Module", "Project", "Rule", "add", "all_rules", "register"]


@dataclass
class Options:
    modern: bool = False


@dataclass
class Finding:
    """Something a rule noticed.

    With `edits` it gets fixed. Without, it is listed for a person to handle.
    """

    rule: str
    module: Module
    line: int
    message: str
    edits: tuple[Edit, ...] = ()
    needs_ha: str | None = None
    removed_in: str | None = None


class Rule:
    """Base class for all rules."""

    id: str = ""
    pack: str = "2027"  # which group it belongs to, see --list-rules
    summary: str = ""
    removed_in: str = ""  # Home Assistant release that drops the old code
    needs_ha: str | None = None  # oldest release the *fixed* code runs on
    auto_fix: bool = True
    # Core symbols this rule handles, used by scripts/missing_rules.py
    covers: tuple[str, ...] = ()

    def check(self, project: Project, options: Options) -> Iterator[Finding]:
        raise NotImplementedError

    def finding(
        self,
        module: Module,
        line: int,
        message: str,
        edits: tuple[Edit, ...] | list[Edit] = (),
        *,
        needs_ha: str | None = None,
        removed_in: str | None = None,
    ) -> Finding:
        return Finding(
            self.id,
            module,
            line,
            message,
            tuple(edits),
            needs_ha if needs_ha is not None else (self.needs_ha if edits else None),
            removed_in or self.removed_in,
        )


_RULES: list[Rule] = []


def add(rule: Rule) -> None:
    _RULES.append(rule)


def register(cls: type[Rule]) -> type[Rule]:
    add(cls())
    return cls


def all_rules() -> list[Rule]:
    for info in pkgutil.iter_modules(__path__):
        if not info.name.startswith("_"):
            importlib.import_module(f"{__name__}.{info.name}")
    return sorted(_RULES, key=lambda rule: rule.id)
