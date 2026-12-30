from functools import cached_property

from .base import DemoBase


class DemoThermostat(DemoBase):
    @property
    def native_current_temperature(self) -> float | None:
        return self.device.current_temperature

    async def async_set_temperature(self, **kwargs):
        if self.current_temperature is not None:
            await self.device.set(self._attr_native_target_temperature)

    # Home Assistant before 2026.11 reads the old names. Delete this
    # block once 2026.11 is the oldest version you support.
    current_temperature = native_current_temperature


class DemoRange(DemoBase):
    @cached_property
    def native_target_temperature_high(self) -> float | None:
        return self.device.high

    # Home Assistant before 2026.11 reads the old names. Delete this
    # block once 2026.11 is the oldest version you support.
    target_temperature_high = property(lambda self: self.native_target_temperature_high)
