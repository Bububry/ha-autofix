import asyncio

PLATFORMS = ["sensor", "switch"]


async def async_setup_entry(hass, entry):
    for platform in PLATFORMS:
        hass.async_create_task(
            hass.config_entries.async_forward_entry_setup(entry, platform)
        )
    await hass.config_entries.async_forward_entry_setup(entry, "light")
    await asyncio.gather(
        *[
            hass.config_entries.async_forward_entry_setup(entry, platform)
            for platform in PLATFORMS
        ]
    )
    hass.async_add_job(hass.config_entries.async_forward_entry_setup(entry, "fan"))
    return True


def setup_later(hass, entry):
    hass.config_entries.async_forward_entry_setup(entry, "cover")
