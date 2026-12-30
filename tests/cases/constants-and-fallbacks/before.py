from homeassistant.components.climate import ClimateEntityStateAttribute
from homeassistant.const import ATTR_MODEL, ATTR_SW_VERSION

try:
    from homeassistant.const import CONCENTRATION_PARTS_PER_MILLION
except ImportError:
    CONCENTRATION_PARTS_PER_MILLION = "ppm"


def info(state):
    return {
        ATTR_MODEL: "x",
        ATTR_SW_VERSION: "1",
        "target": state[ClimateEntityStateAttribute.TEMPERATURE],
        "unit": CONCENTRATION_PARTS_PER_MILLION,
    }
