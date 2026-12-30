from homeassistant import config_entries


class DemoFlow(config_entries.ConfigFlow, domain="demo"):
    VERSION = 1


class OtherFlow(config_entries.ConfigFlow, domain="other"):
    pass
