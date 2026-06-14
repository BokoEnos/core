"""Config flow for the Daikin IR integration."""

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_EMITTER_ENTITY_ID,
    CONF_VARIANT,
    DOMAIN,
    MODEL,
    VARIANT_3FRAME,
    VARIANTS,
)


class DaikinIRConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add one Daikin AC device per flow run."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the infrared emitter and the remote variant for a new AC."""
        errors: dict[str, str] = {}
        if user_input is not None:
            emitter = user_input[CONF_EMITTER_ENTITY_ID]
            await self.async_set_unique_id(emitter)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=MODEL,
                data={
                    CONF_EMITTER_ENTITY_ID: emitter,
                    CONF_VARIANT: user_input[CONF_VARIANT],
                },
            )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_EMITTER_ENTITY_ID): EntitySelector(
                        EntitySelectorConfig(domain="infrared")
                    ),
                    vol.Required(CONF_VARIANT, default=VARIANT_3FRAME): SelectSelector(
                        SelectSelectorConfig(
                            options=VARIANTS,
                            mode=SelectSelectorMode.DROPDOWN,
                            translation_key="variant",
                        )
                    ),
                }
            ),
            errors=errors,
        )
