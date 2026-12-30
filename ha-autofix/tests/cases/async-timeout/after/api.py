"""Talks to a device."""

from __future__ import annotations

import asyncio
import logging

_LOGGER = logging.getLogger(__name__)


async def fetch(client):
    async with asyncio.timeout(10):
        return await client.get()
