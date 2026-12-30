from homeassistant.components.climate import ClimateEntity


class Base:
    def bind(self, attribute, value):
        def update():
            setattr(self, attribute, value)

        return update


class Demo(Base, ClimateEntity):
    def __init__(self):
        self.bind("_attr_native_current_temperature", 20)
        if hasattr(self, "_attr_native_temperature_unit"):
            self.bind("_attr_hvac_mode", "heat")

    # Home Assistant before 2026.11 reads the old names. Delete this
    # block once 2026.11 is the oldest version you support.
    @property
    def native_current_temperature(self):
        return getattr(self, "_attr_native_current_temperature", None)

    @property
    def native_temperature_unit(self):
        return getattr(self, "_attr_native_temperature_unit", None)

    current_temperature = native_current_temperature
    temperature_unit = native_temperature_unit
