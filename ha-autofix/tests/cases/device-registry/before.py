from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    registry = dr.async_get(hass)
    old = (DOMAIN, "abc")
    device = registry.async_get_device(identifiers={old})
    if device is not None and entry.entry_id in device.config_entries:
        pass
    other = registry.async_get_device(identifiers={(DOMAIN, entry.unique_id)})
    api = hass.data[DOMAIN].api.async_get_device("x")
    for item in registry.devices.values():
        if entry.entry_id not in item.config_entries:
            continue
    known = registry.devices.get("id")
    if "id" in registry.devices:
        pass
    for entry_id in device.config_entries:
        hass.config_entries.async_get_entry(entry_id)
    return True


async def async_remove_config_entry_device(hass, config_entry, device_entry):
    return next(iter(device_entry.config_entries)) != config_entry.entry_id


def service(hass, device_id):
    device = dr.async_get(hass).async_get(device_id)
    primary = device.primary_config_entry
    info = dr.DeviceInfo(identifiers={(DOMAIN, "a")}, via_device=(DOMAIN, "hub"))
    return "x" in device.config_entries, primary, info
