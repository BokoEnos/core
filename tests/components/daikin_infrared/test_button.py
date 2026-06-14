"""Tests for the Daikin IR Powerful (boost) button."""

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    ATTR_PRESET_MODE,
    DOMAIN as CLIMATE_DOMAIN,
    PRESET_ECO,
    PRESET_NONE,
    SERVICE_SET_HVAC_MODE,
    SERVICE_SET_PRESET_MODE,
    SERVICE_SET_TEMPERATURE,
    HVACMode,
)
from homeassistant.components.daikin_infrared.const import DOMAIN
from homeassistant.components.daikin_infrared.encoder import build_command
from homeassistant.const import ATTR_ENTITY_ID, ATTR_TEMPERATURE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from tests.common import MockConfigEntry
from tests.components.infrared.common import MockInfraredEmitterEntity


def _powerful_button_id(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    return er.async_get(hass).async_get_entity_id(
        "button", DOMAIN, f"{entry.entry_id}_powerful"
    )


async def test_press_sends_powerful_frame_using_current_climate(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
) -> None:
    """Pressing Powerful sends a frame using current temp/fan/mode + powerful=True."""
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: climate_entity_id, ATTR_HVAC_MODE: HVACMode.HEAT},
        blocking=True,
    )
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: climate_entity_id, ATTR_TEMPERATURE: 24},
        blocking=True,
    )

    button_id = _powerful_button_id(hass, setup_daikin_infrared)
    pre = len(mock_infrared_emitter_entity.send_command_calls)
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: button_id}, blocking=True
    )

    assert len(mock_infrared_emitter_entity.send_command_calls) == pre + 1
    last = mock_infrared_emitter_entity.send_command_calls[-1].get_raw_timings()
    expected = build_command(
        power=True, mode="heat", temp=24, fan="auto", powerful=True
    ).get_raw_timings()
    assert last == expected


async def test_press_resets_climate_preset_to_none(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
) -> None:
    """Powerful clears econo/IE/quiet on the AC; the climate preset_mode mirrors that."""
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: climate_entity_id, ATTR_HVAC_MODE: HVACMode.COOL},
        blocking=True,
    )
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_PRESET_MODE,
        {ATTR_ENTITY_ID: climate_entity_id, ATTR_PRESET_MODE: PRESET_ECO},
        blocking=True,
    )
    assert hass.states.get(climate_entity_id).attributes["preset_mode"] == PRESET_ECO

    await hass.services.async_call(
        BUTTON_DOMAIN,
        SERVICE_PRESS,
        {ATTR_ENTITY_ID: _powerful_button_id(hass, setup_daikin_infrared)},
        blocking=True,
    )

    assert hass.states.get(climate_entity_id).attributes["preset_mode"] == PRESET_NONE
