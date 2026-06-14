"""Common fixtures for the Daikin IR tests."""

import pytest

from homeassistant.components.daikin_infrared.const import (
    CONF_EMITTER_ENTITY_ID,
    CONF_VARIANT,
    DOMAIN,
    VARIANT_3FRAME,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from . import EMITTER_ENTITY_ID

from tests.common import MockConfigEntry


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a Daikin IR config entry bound to the mock infrared emitter."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Test AC",
        data={
            CONF_EMITTER_ENTITY_ID: EMITTER_ENTITY_ID,
            CONF_VARIANT: VARIANT_3FRAME,
        },
        unique_id=f"Test AC::{EMITTER_ENTITY_ID}",
    )


@pytest.fixture
async def setup_daikin_infrared(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """Set up the Daikin IR integration with a single mock config entry."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    return mock_config_entry


@pytest.fixture
def device_id(hass: HomeAssistant, setup_daikin_infrared: MockConfigEntry) -> str:
    """Return the device_id auto-registered for the Daikin IR config entry."""
    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get_device(
        identifiers={(DOMAIN, setup_daikin_infrared.entry_id)}
    )
    assert device is not None
    return device.id


@pytest.fixture
def climate_entity_id(
    hass: HomeAssistant, setup_daikin_infrared: MockConfigEntry
) -> str:
    """Resolve the climate entity_id for the Daikin IR config entry by unique_id."""
    from homeassistant.helpers import entity_registry as er  # noqa: PLC0415

    ent_reg = er.async_get(hass)
    entity_id = ent_reg.async_get_entity_id(
        "climate", DOMAIN, setup_daikin_infrared.entry_id
    )
    assert entity_id is not None
    return entity_id
