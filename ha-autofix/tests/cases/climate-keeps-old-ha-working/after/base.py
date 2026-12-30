from homeassistant.components.climate import ClimateEntity
from homeassistant.const import UnitOfTemperature


class DemoBase(ClimateEntity):
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, device):
        self.device = device
        self._attr_native_target_temperature = 20.0

    def update(self):
        self._attr_native_target_temperature = self.device.target_temperature

    # Home Assistant before 2026.11 reads the old names. Delete this
    # block once 2026.11 is the oldest version you support.
    @property
    def native_target_temperature(self):
        return getattr(self, "_attr_native_target_temperature", None)

    @property
    def native_temperature_unit(self):
        return getattr(self, "_attr_native_temperature_unit", None)

    target_temperature = native_target_temperature
    temperature_unit = native_temperature_unit
