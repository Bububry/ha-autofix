"""Written for Home Assistant 2022. It no longer loads."""

from homeassistant.components.climate import ClimateEntityFeature, HVACMode
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    UnitOfLength,
    UnitOfTemperature,
)


class OldSensor(SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    units = [PERCENTAGE, UnitOfLength.KILOMETERS]
    modes = [HVACMode.HEAT]
    features = ClimateEntityFeature.TARGET_TEMPERATURE
