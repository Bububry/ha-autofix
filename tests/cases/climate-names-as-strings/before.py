from homeassistant.components.climate import ClimateEntity


class Base:
    def bind(self, attribute, value):
        def update():
            setattr(self, attribute, value)

        return update


class Demo(Base, ClimateEntity):
    def __init__(self):
        self.bind("_attr_current_temperature", 20)
        if hasattr(self, "_attr_temperature_unit"):
            self.bind("_attr_hvac_mode", "heat")
