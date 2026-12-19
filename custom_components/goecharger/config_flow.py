import logging
import math
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback

from homeassistant.const import CONF_HOST, CONF_SCAN_INTERVAL
from .const import DOMAIN, CONF_NAME, CONF_CORRECTION_FACTOR
_LOGGER = logging.getLogger(__name__)


DEFAULT_SCAN_INTERVAL = 20
MIN_SCAN_INTERVAL = 10
MAX_SCAN_INTERVAL = 86400


class ConfigFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for go-eCharger setup."""
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Return the options flow; Home Assistant supplies the config entry."""
        return OptionsFlowHandler()

    async def async_step_user(self, info):
        if info is not None:
            _LOGGER.debug(info)
            return self.async_create_entry(title=info[CONF_NAME], data=info)

        return self.async_show_form(
            step_id="user", data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): str,
                    vol.Required(CONF_NAME): str,
                    vol.Optional(
                        CONF_SCAN_INTERVAL, default=20
                    ): int,
                    vol.Required(
                        CONF_CORRECTION_FACTOR, default="1.0"
                    ): str,
                }
            ),
        )


class OptionsFlowHandler(config_entries.OptionsFlowWithReload):
    """Edit polling and energy correction without replacing the device."""

    async def async_step_init(self, user_input=None):
        """Show existing settings, validate changes and reload on save."""
        values = {**self.config_entry.data, **self.config_entry.options}
        errors = {}
        if user_input is not None:
            values.update(user_input)
            try:
                interval = int(values[CONF_SCAN_INTERVAL])
                if not MIN_SCAN_INTERVAL <= interval <= MAX_SCAN_INTERVAL:
                    raise ValueError
            except (KeyError, TypeError, ValueError, OverflowError):
                errors[CONF_SCAN_INTERVAL] = "invalid_scan_interval"
            try:
                factor = float(values[CONF_CORRECTION_FACTOR])
                if not math.isfinite(factor) or factor <= 0:
                    raise ValueError
            except (KeyError, TypeError, ValueError, OverflowError):
                errors[CONF_CORRECTION_FACTOR] = "invalid_correction_factor"
            if not errors:
                return self.async_create_entry(
                    title="",
                    data={
                        **self.config_entry.options,
                        CONF_SCAN_INTERVAL: interval,
                        CONF_CORRECTION_FACTOR: str(factor),
                    },
                )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=values.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): int,
                    vol.Required(
                        CONF_CORRECTION_FACTOR,
                        default=str(values.get(CONF_CORRECTION_FACTOR, "1.0")),
                    ): str,
                }
            ),
            errors=errors,
        )
