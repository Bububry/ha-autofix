"""Talks to a device."""

from __future__ import annotations

import logging

import async_timeout

_LOGGER = logging.getLogger(__name__)


async def fetch(client):
    async with async_timeout.timeout(10):
        return await client.get()
