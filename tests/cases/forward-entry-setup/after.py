import asyncio

PLATFORMS = ["sensor", "switch"]


async def async_setup_entry(hass, entry):
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await hass.config_entries.async_forward_entry_setups(entry, ["light"])
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await hass.config_entries.async_forward_entry_setups(entry, ["fan"])
    return True


def setup_later(hass, entry):
    hass.config_entries.async_forward_entry_setup(entry, "cover")
