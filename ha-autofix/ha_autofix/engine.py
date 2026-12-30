"""Run every rule until nothing more can be fixed. Nothing is written here."""

from __future__ import annotations

import codecs
import difflib
from dataclasses import dataclass, field
from pathlib import Path

from .project import Edit, Module, Project
from .rules import Finding, Options, Rule

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "site-packages",
    "build",
    "dist",
    ".tox",
}


@dataclass
class Result:
    original: dict[str, bytes] = field(default_factory=dict)
    updated: dict[str, bytes] = field(default_factory=dict)
    fixed: list[Finding] = field(default_factory=list)
    manual: list[tuple[Finding, int]] = field(default_factory=list)  # original line
    errors: list[str] = field(default_factory=list)

    @property
    def changed(self) -> list[str]:
        return [rel for rel in self.original if self.original[rel] != self.updated[rel]]


def find_files(root: Path) -> list[Path]:
    """Integration code only: `custom_components/` when the folder has one."""
    if root.is_file():
        return [root]
    base = root / "custom_components"
    base = base if base.is_dir() else root
    return sorted(
        path
        for path in base.rglob("*.py")
        if not SKIP_DIRS & set(path.relative_to(base).parts) and path.is_file()
    )


def _clash(a: Edit, b: Edit) -> bool:
    if a.start == a.end and b.start == b.end:
        return a.start == b.start
    return a.start < b.end and b.start < a.end


def _apply(data: bytes, edits: list[Edit]) -> bytes:
    for edit in sorted(set(edits), key=lambda e: (e.start, e.end), reverse=True):
        data = data[: edit.start] + edit.text.encode() + data[edit.end :]
    return data


def _original_line(original: bytes, updated: bytes, line: int) -> int:
    """Translate a line number in the fixed file back to the file on disk."""
    before, after = original.splitlines(), updated.splitlines()
    blocks = difflib.SequenceMatcher(None, before, after, autojunk=False)
    for tag, i1, i2, j1, j2 in blocks.get_opcodes():
        if j1 <= line - 1 < j2:
            return i1 + 1 + min(line - 1 - j1, max(i2 - i1 - 1, 0))
    return line


def run(root: Path, files: list[Path], rules: list[Rule], options: Options) -> Result:
    result = Result()
    base = root.parent if root.is_file() else root
    paths, modules = {}, {}
    for path in files:
        rel = path.relative_to(base).as_posix()
        raw = path.read_bytes()
        try:
            modules[rel] = Module(path, rel, raw)
        except (SyntaxError, ValueError, UnicodeError) as error:
            result.errors.append(f"{rel}: skipped, could not parse it ({error})")
            continue
        paths[rel] = path
        result.original[rel] = result.updated[rel] = raw

    frozen: set[str] = set()
    for _ in range(20):  # a later pass picks up edits that overlapped earlier ones
        project = Project(list(modules.values()))
        findings = []
        for rule in rules:
            try:
                findings += [
                    finding
                    for finding in rule.check(project, options)
                    if not finding.module.ignored(finding.line)
                ]
            except Exception as error:  # one broken rule must not stop the rest
                message = (
                    f"Rule {rule.id} crashed ({error!r}). Please report this as a bug."
                )
                if message not in result.errors:
                    result.errors.append(message)
        taken: dict[str, list[Edit]] = {}
        applied: list[Finding] = []
        for finding in findings:
            rel = finding.module.rel
            if not finding.edits or rel in frozen:
                continue
            existing = taken.get(rel, [])
            if any(_clash(a, b) for a in finding.edits for b in existing):
                continue
            taken[rel] = [*existing, *finding.edits]
            applied.append(finding)
        if not applied:
            break
        for rel, edits in taken.items():
            module = modules[rel]
            data = _apply(module.data, edits)
            raw = (codecs.BOM_UTF8 if module.bom else b"") + data
            try:
                compile(data, rel, "exec", dont_inherit=True)
                modules[rel] = Module(paths[rel], rel, raw)
            except SyntaxError as error:
                frozen.add(rel)
                applied = [f for f in applied if f.module.rel != rel]
                result.errors.append(
                    f"{rel}: the fix would have broken this file, so it was left "
                    f"alone. Please report this as a bug ({error})."
                )
                continue
            result.updated[rel] = raw
        result.fixed += applied

    for finding in findings:
        if not finding.edits:
            rel = finding.module.rel
            line = _original_line(
                result.original[rel], result.updated[rel], finding.line
            )
            result.manual.append((finding, line))
    return result
