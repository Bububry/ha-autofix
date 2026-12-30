from homeassistant.components.water_heater import WaterHeaterEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity


class Tank(CoordinatorEntity, WaterHeaterEntity):
    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_native_temperature_unit = coordinator.unit

    @property
    def native_current_temperature(self):
        return self.coordinator.data["water"]

    # Home Assistant before 2026.11 reads the old names. Delete this
    # block once 2026.11 is the oldest version you support.
    @property
    def native_temperature_unit(self):
        return getattr(self, "_attr_native_temperature_unit", None)

    temperature_unit = native_temperature_unit
    current_temperature = native_current_temperature
