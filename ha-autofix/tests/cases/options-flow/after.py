from homeassistant import config_entries


class Handler(config_entries.OptionsFlow):
    def __init__(self, config_entry):
        """Start the flow."""
        self.options = dict(config_entry.options)

    async def async_step_init(self, user_input=None):
        return self.async_show_form(data=self.config_entry.data)


class Tiny(config_entries.OptionsFlow):
    def __init__(self, entry):
        pass
