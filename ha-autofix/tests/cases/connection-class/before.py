from homeassistant import config_entries
from homeassistant.config_entries import CONN_CLASS_CLOUD_POLL


class DemoFlow(config_entries.ConfigFlow, domain="demo"):
    VERSION = 1
    CONNECTION_CLASS = CONN_CLASS_CLOUD_POLL


class OtherFlow(config_entries.ConfigFlow, domain="other"):
    CONNECTION_CLASS = config_entries.CONN_CLASS_LOCAL_PUSH
