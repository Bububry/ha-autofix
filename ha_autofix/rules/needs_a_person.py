"""Changes that alter behavior, so a person has to make them.

Each of these is a candidate for a real fixer. That makes a good contribution.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from . import Finding, Project, Rule, register

DR = "homeassistant.helpers.device_registry"
TRACKERS = {"TrackerEntity", "ScannerEntity", "BaseTrackerEntity"}


def _device_info_calls(module):
    """DeviceInfo(...) and async_get_or_create(...) calls."""
    for node in module.nodes:
        if isinstance(node, ast.Call):
            name = ast.unparse(node.func).rpartition(".")[2]
            if name in ("DeviceInfo", "async_get_or_create", "async_update_device"):
                yield name, node


@register
class ViaDevice(Rule):
    id = "via-device"
    summary = "via_device (identifier) becomes via_device_id (registry id)"
    removed_in = "2027.8"
    auto_fix = False
    covers = (f"{DR}.DeviceInfo.via_device", "homeassistant.const.ATTR_VIA_DEVICE")
    ADVICE = (
        "via_device is removed in 2027.8. Use via_device_id="
        "dr.async_get_device_id_by_identifier(hass, identifier, "
        "config_entry_id=entry.entry_id)."
    )

    def check(self, project: Project, options) -> Iterator[Finding]:
        for module in project.modules:
            found = [
                keyword
                for _, call in _device_info_calls(module)
                for keyword in call.keywords
                if keyword.arg == "via_device"
            ]
            for node in module.nodes:
                if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
                    if ast.unparse(node.slice) == "'via_device'":
                        found.append(node)
                elif isinstance(node, ast.Dict):
                    keys = [k.value for k in node.keys if isinstance(k, ast.Constant)]
                    if "via_device" in keys and "identifiers" in keys:
                        found.append(node)
            found += [
                node
                for node in module.nodes
                if isinstance(node, (ast.Name, ast.Attribute))
                and module.resolve(node) == "homeassistant.const.ATTR_VIA_DEVICE"
            ]
            for node in found:
                if not module.guarded(node):
                    yield self.finding(module, node.lineno, self.ADVICE)


@register
class DeviceUpdateParams(Rule):
    id = "device-update-params"
    summary = "add_/remove_config_entry_id leave async_update_device"
    removed_in = "2027.8"
    auto_fix = False
    covers = tuple(
        f"{DR}.DeviceRegistry.async_update_device.{name}"
        for name in (
            "add_config_entry_id",
            "remove_config_entry_id",
            "add_config_subentry_id",
            "remove_config_subentry_id",
        )
    )

    def check(self, project: Project, options) -> Iterator[Finding]:
        names = {name.rpartition(".")[2] for name in self.covers}
        for module in project.modules:
            for _, call in _device_info_calls(module):
                used = [k.arg for k in call.keywords if k.arg in names]
                if used and not module.guarded(call):
                    yield self.finding(
                        module,
                        call.lineno,
                        f"{', '.join(used)} is removed in 2027.8. Move with "
                        "new_config_entry_id=, or call async_remove_device().",
                    )


@register
class DefaultDeviceInfo(Rule):
    id = "default-device-info"
    summary = "default_name / default_model / default_manufacturer are removed"
    removed_in = "2027.9"
    auto_fix = False
    covers = tuple(
        f"{DR}.DeviceInfo.{n}"
        for n in ("default_name", "default_model", "default_manufacturer")
    )

    def check(self, project: Project, options) -> Iterator[Finding]:
        for module in project.modules:
            for _, call in _device_info_calls(module):
                for keyword in call.keywords:
                    if keyword.arg in ("default_name", "default_model",
                                       "default_manufacturer"):
                        yield self.finding(
                            module,
                            keyword.lineno,
                            f"{keyword.arg} is removed in 2027.9. "
                            f"Use {keyword.arg.removeprefix('default_')}.",
                        )


@register
class TrackerAttributes(Rule):
    id = "tracker-attributes"
    summary = "Device trackers lose location_name and battery_level"
    removed_in = "2027.7"
    auto_fix = False
    covers = (
        "homeassistant.components.device_tracker.TrackerEntity.location_name",
        "homeassistant.components.device_tracker.BaseTrackerEntity.battery_level",
    )

    def check(self, project: Project, options) -> Iterator[Finding]:
        old = {
            "location_name": "location_name is removed in 2027.7. Use in_zones.",
            "battery_level": "battery_level on trackers is removed in 2027.7. "
            "Add a separate battery sensor.",
        }
        for klass in project.classes:
            bases = {
                base.rpartition(".")[2]
                for k in (klass, *klass.ancestors())
                for base in k.external_bases
            }
            if not bases & TRACKERS:
                continue
            for node in klass.node.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    names = [node.name]
                elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = getattr(node, "targets", None) or [node.target]
                    names = [ast.unparse(t).removeprefix("_attr_") for t in targets]
                else:
                    continue
                for name in names:
                    if name in old and not klass.module.guarded(node):
                        yield self.finding(klass.module, node.lineno, old[name])
