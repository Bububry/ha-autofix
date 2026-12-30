from homeassistant import config_entries


class Handler(config_entries.OptionsFlow):
    def __init__(self, config_entry):
        """Start the flow."""
        self.config_entry = config_entry
        self.options = dict(self.config_entry.options)

    async def async_step_init(self, user_input=None):
        return self.async_show_form(data=self.config_entry.data)


class Tiny(config_entries.OptionsFlow):
    def __init__(self, entry):
        self.config_entry = entry
