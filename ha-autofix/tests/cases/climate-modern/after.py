from homeassistant.components import climate


class Demo(climate.ClimateEntity):
    _attr_native_temperature_unit = "°C"

    @property
    def native_target_temperature(self):
        return self._target

    @native_target_temperature.setter
    def native_target_temperature(self, value):
        self._target = value

    def update(self):
        self._attr_native_current_temperature = self.coordinator.data.current_temperature
        self.log(self.native_target_temperature, self.hass.config.units.temperature_unit)
