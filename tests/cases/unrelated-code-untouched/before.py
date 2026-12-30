"""Same words, different objects: none of this may change."""


class Api:
    CONNECTION_CLASS = "cloud"

    @property
    def current_temperature(self):
        return self._value

    def refresh(self, coordinator, client):
        self.temperature_unit = client.temperature_unit
        for device in coordinator.devices.values():
            device.config_entries.append(1)
        return client.async_get_device("x"), coordinator.devices.get("y")


class SensorThing(SensorEntity):
    _attr_temperature_unit = "x"
