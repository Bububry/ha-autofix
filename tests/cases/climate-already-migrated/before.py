from homeassistant.components.climate import ClimateEntity


class Demo(ClimateEntity):
    @property
    def native_current_temperature(self):
        return self.device.temperature

    current_temperature = native_current_temperature
