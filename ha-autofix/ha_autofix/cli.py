"""Command line interface. Previews by default; `--write` changes files."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

from . import __version__
from .engine import Result, find_files, run
from .rules import Options, all_rules

URL = "https://developers.home-assistant.io/blog/"


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text)[:2])


def _find_hacs(root: Path) -> Path | None:
    start = root.resolve()
    start = start.parent if start.is_file() else start
    for folder in [start, *start.parents][:3]:
        if (folder / "hacs.json").is_file():
            return folder / "hacs.json"
    return None


def _declared(hacs: Path | None) -> str | None:
    if hacs is None:
        return None
    try:
        return json.loads(hacs.read_text(encoding="utf-8")).get("homeassistant")
    except (ValueError, AttributeError):
        return None


def _set_minimum(hacs: Path, version: str) -> None:
    text = hacs.read_text(encoding="utf-8")
    pattern = r'("homeassistant"\s*:\s*")[^"]*(")'
    if re.search(pattern, text):
        text = re.sub(pattern, rf"\g<1>{version}.0\g<2>", text)
    else:
        data = json.loads(text)
        data["homeassistant"] = f"{version}.0"
        text = json.dumps(data, indent=2) + "\n"
    hacs.write_text(text, encoding="utf-8")


def _needed(result: Result) -> str | None:
    versions = [f.needs_ha for f in result.fixed if f.needs_ha]
    return max(versions, key=_version) if versions else None


def _diff(result: Result) -> str:
    out = []
    for rel in result.changed:
        before = result.original[rel].decode("utf-8-sig", "replace").splitlines(True)
        after = result.updated[rel].decode("utf-8-sig", "replace").splitlines(True)
        out += difflib.unified_diff(before, after, f"a/{rel}", f"b/{rel}")
    return "".join(line if line.endswith("\n") else line + "\n" for line in out)


def _report(result: Result, declared: str | None, needed: str | None) -> str:
    """A pull request description the maintainer can paste and edit."""
    lines = [
        "## Home Assistant compatibility fixes",
        "",
        f"Made with ha-autofix {__version__}. Please review before merging.",
        "",
    ]
    if result.fixed:
        lines += ["### Changed", ""]
        for finding in result.fixed:
            lines.append(
                f"- `{finding.module.rel}`: {finding.message} "
                f"(removal date: {finding.removed_in})"
            )
        lines.append("")
    if result.manual:
        lines += ["### Still needs a person", ""]
        for finding, line in result.manual:
            lines.append(f"- `{finding.module.rel}:{line}`: {finding.message}")
        lines.append("")
    lines += ["### Minimum Home Assistant version", ""]
    if needed:
        current = f"`hacs.json` says {declared}." if declared else "None declared."
        lines.append(f"These changes need {needed} or newer. {current}")
    else:
        lines.append("These changes do not raise the minimum version.")
    return "\n".join(lines) + "\n"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ha-autofix",
        description="Fix Home Assistant integration code that broke or is about to.",
        epilog=f"Why these changes are needed: {URL}",
    )
    parser.add_argument("path", nargs="?", default=".", help="integration folder")
    parser.add_argument("--write", action="store_true", help="change the files")
    parser.add_argument(
        "--check", action="store_true", help="exit 1 if anything can be fixed (CI)"
    )
    parser.add_argument(
        "--modern",
        action="store_true",
        help="rename temperatures without aliases for older Home Assistant",
    )
    parser.add_argument(
        "--bump-min-version",
        action="store_true",
        help="with --write, raise the minimum version in hacs.json if needed",
    )
    parser.add_argument("--report", metavar="FILE", help="write a PR description")
    parser.add_argument("--pack", nargs="+", metavar="PACK", help="run these packs")
    parser.add_argument("--only", nargs="+", metavar="RULE", help="run these rules")
    parser.add_argument("--skip", nargs="+", metavar="RULE", help="skip these rules")
    parser.add_argument("--no-diff", action="store_true", help="hide the diff")
    parser.add_argument("--list-rules", action="store_true", help="show all rules")
    parser.add_argument("--version", action="version", version=__version__)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    rules = all_rules()
    if args.list_rules:
        for rule in rules:
            kind = "fixes" if rule.auto_fix else "reports"
            print(
                f"{rule.pack:13} {rule.id:26} {rule.removed_in:7} {kind:8} "
                f"{rule.summary}"
            )
        return 0

    packs = {rule.pack for rule in rules}
    if args.pack:
        if set(args.pack) - packs:
            print(f"Packs are: {', '.join(sorted(packs))}", file=sys.stderr)
            return 2
        rules = [rule for rule in rules if rule.pack in args.pack]
    known = {rule.id for rule in rules}
    unknown = set((args.only or []) + (args.skip or [])) - known
    if unknown:
        print(f"Unknown rule: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    rules = [
        rule
        for rule in rules
        if (not args.only or rule.id in args.only) and rule.id not in (args.skip or [])
    ]

    root = Path(args.path)
    if not root.exists():
        print(f"No such path: {root}", file=sys.stderr)
        return 2
    files = find_files(root)
    if not files:
        print(f"No Python files under {root}", file=sys.stderr)
        return 2

    result = run(root, files, rules, Options(modern=args.modern))

    rows = [
        (f.module.rel, f.line, "fix", f.rule, f.message) for f in result.fixed
    ] + [(f.module.rel, line, "YOU", f.rule, f.message) for f, line in result.manual]
    current = None
    for rel, line, kind, rule, message in sorted(rows):
        if rel != current:
            current = rel
            print(f"\n{rel}")
        print(f"  L{line:<5} {kind:4} {rule:24} {message}")
    for error in result.errors:
        print(f"\n! {error}")

    if result.changed and not args.no_diff and not args.check:
        print()
        print(_diff(result), end="")

    base = root.parent if root.is_file() else root
    if args.write:
        for rel in result.changed:
            (base / rel).write_bytes(result.updated[rel])

    hacs = _find_hacs(root)
    declared, needed = _declared(hacs), _needed(result)
    def count(number: int, word: str, plural: str) -> str:
        return f"{number} {word if number == 1 else plural}"

    print(
        f"\nScanned {count(len(result.original), 'file', 'files')}: "
        f"{count(len(result.fixed), 'fix', 'fixes')} in "
        f"{count(len(result.changed), 'file', 'files')}, "
        f"{len(result.manual)} for you to check."
    )
    if needed and (not declared or _version(declared) < _version(needed)):
        print(
            f"These fixes need Home Assistant {needed}+ "
            f"(hacs.json says {declared or 'nothing'})."
        )
        if args.write and args.bump_min_version and hacs:
            _set_minimum(hacs, needed)
            print(f"Updated {hacs}.")
    if result.changed:
        print(
            "Files updated. Review the diff before committing."
            if args.write
            else "Nothing written yet. Add --write to apply."
        )
    if args.report:
        Path(args.report).write_text(
            _report(result, declared, needed), encoding="utf-8"
        )
        print(f"Wrote {args.report}")

    if result.errors:
        return 2
    return 1 if args.check and result.changed else 0
