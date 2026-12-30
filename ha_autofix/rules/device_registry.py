"""A device now belongs to exactly one config entry.

https://developers.home-assistant.io/blog/2026/07/21/device-registry-single-config-entry

Fixed only where the code proves what the object is; otherwise reported.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from . import Edit, Finding, Module, Project, Rule, register
from ..devices import (
    DR,
    device_entry,
    functions_around,
    is_registry,
)


def _nodes(project: Project, kind):
    for module in project.modules:
        for node in module.nodes:
            if isinstance(node, kind):
                yield module, node


@register
class DeviceLookup(Rule):
    id = "device-lookup"
    summary = "async_get_device becomes async_get_device_by_identifier"
    removed_in = "2027.8"
    needs_ha = "2026.8"
    covers = ("homeassistant.helpers.device_registry.DeviceRegistry.async_get_device",)

    def check(self, project: Project, options) -> Iterator[Finding]:
        for module, call in _nodes(project, ast.Call):
            func = call.func
            if not (
                isinstance(func, ast.Attribute)
                and func.attr == "async_get_device"
                and is_registry(module, func.value)
            ) or module.guarded(call):
                continue
            keywords = {k.arg: k.value for k in call.keywords}
            positional = dict(zip(("identifiers", "connections"), call.args))
            arguments = positional | keywords
            identifier = self._own_identifier(module, call, arguments)
            entry = self._config_entry(call)
            if identifier and entry:
                _, end = module.span(call)
                _, func_end = module.span(func)
                arguments = f"({identifier}, {entry}.entry_id)"
                line_length = len(module.line_text(func.end_lineno)[: func.end_col_offset])
                if line_length + len("_by_identifier") + len(arguments) > 88:
                    nl, indent = module.newline, module.indent_of(call.lineno)
                    arguments = (
                        f"({nl}{indent}    {identifier}, {entry}.entry_id{nl}{indent})"
                    )
                edits = [
                    module.rename_attr(func, "async_get_device_by_identifier"),
                    Edit(func_end, end, arguments),
                ]
                yield self.finding(
                    module,
                    call.lineno,
                    f"async_get_device → by_identifier, scoped to {entry}",
                    edits,
                )
            else:
                yield self.finding(
                    module,
                    call.lineno,
                    "async_get_device is removed in 2027.8. Use "
                    "async_get_device_by_identifier(identifier, config_entry_id).",
                )

    def _own_identifier(self, module: Module, call, arguments) -> str | None:
        """Source of the single `(DOMAIN, ...)` identifier being looked up."""
        if set(arguments) != {"identifiers"}:
            return None
        value = arguments["identifiers"]
        if not isinstance(value, ast.Set) or len(value.elts) != 1:
            return None

        def ours(node):
            return (
                isinstance(node, ast.Tuple)
                and len(node.elts) == 2
                and isinstance(node.elts[0], ast.Name)
                and node.elts[0].id == "DOMAIN"
            )

        item = value.elts[0]
        if ours(item):
            text = module.src(item)
            return text if text.startswith("(") else f"({text})"
        if isinstance(item, ast.Name):
            for func in functions_around(call):
                values = [
                    n.value
                    for n in ast.walk(func)
                    if isinstance(n, ast.Assign)
                    and any(
                        isinstance(t, ast.Name) and t.id == item.id for t in n.targets
                    )
                ]
                if values:
                    return item.id if all(ours(v) for v in values) else None
        return None

    def _config_entry(self, call) -> str | None:
        """A function argument annotated as some kind of ConfigEntry."""
        for func in functions_around(call):
            for arg in func.args.posonlyargs + func.args.args + func.args.kwonlyargs:
                if arg.annotation is None:
                    continue
                text = ast.unparse(arg.annotation).strip("'\"")
                if text.split("[")[0].endswith("ConfigEntry"):
                    return arg.arg
        return None


@register
class DeviceConfigEntries(Rule):
    id = "device-config-entries"
    summary = "DeviceEntry.config_entries becomes config_entry_id"
    removed_in = "2027.10"
    needs_ha = "2026.8"
    covers = (
        "homeassistant.helpers.device_registry.DeviceEntry.config_entries",
        "homeassistant.helpers.device_registry.DeviceEntry.primary_config_entry",
    )
    ADVICE = (
        "DeviceEntry.config_entries is removed in 2027.10. Use config_entry_id, or "
        "dr.async_get_device_and_config_entry_for_domain()."
    )

    def check(self, project: Project, options) -> Iterator[Finding]:
        for module, node in _nodes(project, ast.Attribute):
            if node.attr not in ("config_entries", "primary_config_entry"):
                continue
            kind = device_entry(module, node.value)
            if module.guarded(node):
                continue
            name = ast.unparse(node.value)
            if kind is None:
                looks = "device" in name.lower() and "hass" not in name
                uses_registry = any(v.startswith(DR) for v in module.imports.values())
                if looks and uses_registry and "registry" not in name:
                    yield self.finding(module, node.lineno, self.ADVICE)
                continue
            if node.attr == "primary_config_entry":
                edit = module.rename_attr(node, "config_entry_id")
                yield self.finding(
                    module, node.lineno, f"{name}.config_entry_id", [edit]
                )
                continue
            edit = self._rewrite(module, node, name) if kind == "safe" else None
            if edit:
                yield self.finding(
                    module, node.lineno, f"{name}.config_entry_id", [edit]
                )
            else:
                yield self.finding(module, node.lineno, self.ADVICE)

    def _rewrite(self, module: Module, node: ast.Attribute, name: str):
        new = f"{name}.config_entry_id"
        parent = node.parent
        if (
            isinstance(parent, ast.Compare)
            and len(parent.ops) == 1
            and parent.comparators[0] is node
            and isinstance(parent.ops[0], (ast.In, ast.NotIn))
        ):
            sign = "==" if isinstance(parent.ops[0], ast.In) else "!="
            return module.replace(parent, f"{new} {sign} {module.src(parent.left)}")
        # next(iter(device.config_entries)) and list(device.config_entries)[0]
        if isinstance(parent, ast.Call) and ast.unparse(parent.func) == "iter":
            outer = parent.parent
            if isinstance(outer, ast.Call) and ast.unparse(outer.func) == "next":
                return module.replace(outer, new)
        if isinstance(parent, ast.Call) and ast.unparse(parent.func) == "list":
            outer = parent.parent
            if isinstance(outer, ast.Subscript) and ast.unparse(outer.slice) == "0":
                return module.replace(outer, new)
        return None


@register
class DeviceRegistryDevices(Rule):
    id = "device-registry-devices"
    summary = "DeviceRegistry.devices is no longer a dict"
    removed_in = "2027.9"
    covers = ("homeassistant.helpers.device_registry.DeviceRegistry.devices",)

    def check(self, project: Project, options) -> Iterator[Finding]:
        for module, node in _nodes(project, ast.Attribute):
            if node.attr != "devices" or module.guarded(node):
                continue
            if not is_registry(module, node.value):
                continue
            registry = module.src(node.value)
            parent = node.parent
            call = getattr(parent, "parent", None)
            called = isinstance(call, ast.Call) and call.func is parent
            method = parent.attr if isinstance(parent, ast.Attribute) else None

            if method == "values" and called and not call.args:
                yield self.finding(
                    module,
                    node.lineno,
                    f"{registry}.devices.values() → {registry}.devices",
                    [module.replace(call, module.src(node))],
                    needs_ha="2026.9",
                )
            elif method == "get" and called and self._plain_get(call):
                first = module.src(call.args[0])
                yield self.finding(
                    module,
                    node.lineno,
                    f"{registry}.devices.get() → {registry}.async_get()",
                    [module.replace(call, f"{registry}.async_get({first})")],
                )
            elif (
                isinstance(parent, ast.Compare)
                and len(parent.ops) == 1
                and parent.comparators[0] is node
                and isinstance(parent.ops[0], (ast.In, ast.NotIn))
            ):
                if device_entry(module, parent.left):
                    continue  # `entry in registry.devices` is the new, valid form
                test = "is not" if isinstance(parent.ops[0], ast.In) else "is"
                left = module.src(parent.left)
                yield self.finding(
                    module,
                    node.lineno,
                    f"`in {registry}.devices` → {registry}.async_get()",
                    [
                        module.replace(
                            parent, f"{registry}.async_get({left}) {test} None"
                        )
                    ],
                )
            elif method in ("keys", "items", "get", "get_entry") or isinstance(
                parent, ast.Subscript
            ):
                yield self.finding(
                    module,
                    node.lineno,
                    f"{registry}.devices is not a dict after 2027.9. Use "
                    "async_get(device_id) or iterate over the entries.",
                )

    def _plain_get(self, call: ast.Call) -> bool:
        if call.keywords or len(call.args) not in (1, 2):
            return False
        default = call.args[1] if len(call.args) == 2 else None
        return default is None or ast.unparse(default) == "None"
