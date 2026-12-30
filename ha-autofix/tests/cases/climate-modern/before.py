from homeassistant.components import climate


class Demo(climate.ClimateEntity):
    _attr_temperature_unit = "°C"

    @property
    def target_temperature(self):
        return self._target

    @target_temperature.setter
    def target_temperature(self, value):
        self._target = value

    def update(self):
        self._attr_current_temperature = self.coordinator.data.current_temperature
        self.log(self.target_temperature, self.hass.config.units.temperature_unit)
