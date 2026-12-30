from functools import cached_property

from .base import DemoBase


class DemoThermostat(DemoBase):
    @property
    def current_temperature(self) -> float | None:
        return self.device.current_temperature

    async def async_set_temperature(self, **kwargs):
        if self.current_temperature is not None:
            await self.device.set(self._attr_target_temperature)


class DemoRange(DemoBase):
    @cached_property
    def target_temperature_high(self) -> float | None:
        return self.device.high
