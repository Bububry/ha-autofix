from homeassistant.components.device_tracker import (
    ScannerEntity,
    SourceType,
    TrackerEntity,
)


class Phone(TrackerEntity):
    _attr_location_name = "home"
    source_type = SourceType.GPS


class Laptop(ScannerEntity):
    pass
