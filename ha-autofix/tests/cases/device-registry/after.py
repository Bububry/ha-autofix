from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    registry = dr.async_get(hass)
    old = (DOMAIN, "abc")
    device = registry.async_get_device_by_identifier(old, entry.entry_id)
    if device is not None and device.config_entry_id == entry.entry_id:
        pass
    other = registry.async_get_device_by_identifier(
        (DOMAIN, entry.unique_id), entry.entry_id
    )
    api = hass.data[DOMAIN].api.async_get_device("x")
    for item in registry.devices:
        if item.config_entry_id != entry.entry_id:
            continue
    known = registry.async_get("id")
    if registry.async_get("id") is not None:
        pass
    for entry_id in device.config_entries:
        hass.config_entries.async_get_entry(entry_id)
    return True


async def async_remove_config_entry_device(hass, config_entry, device_entry):
    return device_entry.config_entry_id != config_entry.entry_id


def service(hass, device_id):
    device = dr.async_get(hass).async_get(device_id)
    primary = device.config_entry_id
    info = dr.DeviceInfo(identifiers={(DOMAIN, "a")}, via_device=(DOMAIN, "hub"))
    return "x" in device.config_entries, primary, info
