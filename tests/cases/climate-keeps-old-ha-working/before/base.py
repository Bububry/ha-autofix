from homeassistant.components.climate import ClimateEntity
from homeassistant.const import UnitOfTemperature


class DemoBase(ClimateEntity):
    _attr_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, device):
        self.device = device
        self._attr_target_temperature = 20.0

    def update(self):
        self._attr_target_temperature = self.device.target_temperature
