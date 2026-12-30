from asyncio import timeout
from datetime import timedelta

from homeassistant.core import HomeAssistant


async def update(hass: HomeAssistant, client):
    async with timeout(timedelta(seconds=5).total_seconds()):
        await client.update()
