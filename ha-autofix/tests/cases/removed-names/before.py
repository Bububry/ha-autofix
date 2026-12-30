"""Written for Home Assistant 2022. It no longer loads."""

from homeassistant.components.climate.const import (
    HVAC_MODE_HEAT,
    SUPPORT_TARGET_TEMPERATURE,
)
from homeassistant.components.sensor import STATE_CLASS_MEASUREMENT, SensorEntity
from homeassistant.const import (
    DEVICE_CLASS_TEMPERATURE,
    LENGTH_KILOMETERS,
    PERCENTAGE,
    TEMP_CELSIUS,
)


class OldSensor(SensorEntity):
    _attr_device_class = DEVICE_CLASS_TEMPERATURE
    _attr_state_class = STATE_CLASS_MEASUREMENT
    _attr_native_unit_of_measurement = TEMP_CELSIUS
    units = [PERCENTAGE, LENGTH_KILOMETERS]
    modes = [HVAC_MODE_HEAT]
    features = SUPPORT_TARGET_TEMPERATURE
