"""Tests for the Daikin IR config flow."""

from homeassistant.components.daikin_infrared.const import (
    CONF_EMITTER_ENTITY_ID,
    CONF_VARIANT,
    DOMAIN,
    MODEL,
    VARIANT_1FRAME,
    VARIANT_3FRAME,
)
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from . import EMITTER_ENTITY_ID

from tests.common import MockConfigEntry


async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    """A user flow picking an infrared emitter + variant creates a config entry."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_EMITTER_ENTITY_ID: EMITTER_ENTITY_ID,
            CONF_VARIANT: VARIANT_1FRAME,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == MODEL
    assert result["data"] == {
        CONF_EMITTER_ENTITY_ID: EMITTER_ENTITY_ID,
        CONF_VARIANT: VARIANT_1FRAME,
    }


async def test_duplicate_emitter_aborts(hass: HomeAssistant) -> None:
    """Configuring the same emitter twice is rejected."""
    MockConfigEntry(
        domain=DOMAIN,
        title=MODEL,
        data={CONF_EMITTER_ENTITY_ID: EMITTER_ENTITY_ID},
        unique_id=EMITTER_ENTITY_ID,
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_EMITTER_ENTITY_ID: EMITTER_ENTITY_ID,
            CONF_VARIANT: VARIANT_3FRAME,
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
