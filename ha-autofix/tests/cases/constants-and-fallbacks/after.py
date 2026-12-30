from homeassistant.components.climate import ClimateEntityStateAttribute

try:
    from homeassistant.const import CONCENTRATION_PARTS_PER_MILLION
except ImportError:
    CONCENTRATION_PARTS_PER_MILLION = "ppm"


def info(state):
    return {
        "model": "x",
        "sw_version": "1",
        "target": state[ClimateEntityStateAttribute.TARGET_TEMPERATURE],
        "unit": CONCENTRATION_PARTS_PER_MILLION,
    }
