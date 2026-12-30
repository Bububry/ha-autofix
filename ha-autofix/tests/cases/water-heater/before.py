from homeassistant.components.water_heater import WaterHeaterEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity


class Tank(CoordinatorEntity, WaterHeaterEntity):
    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_temperature_unit = coordinator.unit

    @property
    def current_temperature(self):
        return self.coordinator.data["water"]
