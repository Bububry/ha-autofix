from homeassistant.components.climate import ClimateEntity


class Demo(ClimateEntity):
    # keys of previously saved data, not attribute names
    _restore_keys = {"_attr_target_temperature": "_target"}

    def update(self):
        self._attr_target_temperature = 21
