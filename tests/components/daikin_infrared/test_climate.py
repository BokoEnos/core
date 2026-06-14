"""Tests for the Daikin IR Climate entity."""

import pytest

from homeassistant.components.climate import (
    ATTR_FAN_MODE,
    ATTR_HVAC_MODE,
    ATTR_PRESET_MODE,
    ATTR_SWING_MODE,
    DOMAIN as CLIMATE_DOMAIN,
    PRESET_ECO,
    PRESET_NONE,
    SERVICE_SET_FAN_MODE,
    SERVICE_SET_HVAC_MODE,
    SERVICE_SET_PRESET_MODE,
    SERVICE_SET_SWING_MODE,
    SERVICE_SET_TEMPERATURE,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    SWING_BOTH,
    SWING_VERTICAL,
    HVACMode,
)
from homeassistant.components.daikin_infrared.climate import (
    PRESET_ALL,
    PRESET_ECO_INTELLIGENT_EYE,
    PRESET_ECO_OUTDOOR_QUIET,
    PRESET_INTELLIGENT_EYE,
    PRESET_OUTDOOR_QUIET,
    PRESET_OUTDOOR_QUIET_INTELLIGENT_EYE,
)
from homeassistant.components.daikin_infrared.encoder import (
    DaikinCommand,
    build_command,
)
from homeassistant.const import ATTR_ENTITY_ID, ATTR_TEMPERATURE
from homeassistant.core import HomeAssistant

from tests.common import MockConfigEntry
from tests.components.infrared.common import MockInfraredEmitterEntity


async def _call(
    hass: HomeAssistant, entity_id: str, service: str, data: dict[str, object]
) -> None:
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        service,
        {ATTR_ENTITY_ID: entity_id, **data},
        blocking=True,
    )


async def test_climate_entity_is_assumed_state_and_off(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
) -> None:
    """Climate entity exists, starts off, is assumed_state, exposes a preset slot."""
    state = hass.states.get(climate_entity_id)
    assert state is not None
    assert state.state == HVACMode.OFF
    assert state.attributes["assumed_state"] is True
    assert state.attributes["preset_mode"] == PRESET_NONE
    assert set(state.attributes["preset_modes"]) == {
        PRESET_NONE,
        PRESET_ECO,
        PRESET_OUTDOOR_QUIET,
        PRESET_INTELLIGENT_EYE,
        PRESET_ECO_OUTDOOR_QUIET,
        PRESET_ECO_INTELLIGENT_EYE,
        PRESET_OUTDOOR_QUIET_INTELLIGENT_EYE,
        PRESET_ALL,
    }
    assert mock_infrared_emitter_entity.send_command_calls == []


async def test_set_hvac_mode_dispatches(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
) -> None:
    """Setting a mode sends one frame matching the assumed state."""
    await _call(
        hass, climate_entity_id, SERVICE_SET_HVAC_MODE, {ATTR_HVAC_MODE: HVACMode.COOL}
    )

    assert len(mock_infrared_emitter_entity.send_command_calls) == 1
    command = mock_infrared_emitter_entity.send_command_calls[0]
    assert isinstance(command, DaikinCommand)
    expected = build_command(
        power=True, mode="cool", temp=21, fan="auto"
    ).get_raw_timings()
    assert command.get_raw_timings() == expected
    assert hass.states.get(climate_entity_id).state == HVACMode.COOL


async def test_set_temperature_dispatches_with_current_mode(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
) -> None:
    """Changing temperature sends a frame carrying the existing mode + new temp."""
    await _call(
        hass, climate_entity_id, SERVICE_SET_HVAC_MODE, {ATTR_HVAC_MODE: HVACMode.HEAT}
    )
    await _call(
        hass, climate_entity_id, SERVICE_SET_TEMPERATURE, {ATTR_TEMPERATURE: 24}
    )

    last = mock_infrared_emitter_entity.send_command_calls[-1].get_raw_timings()
    expected = build_command(
        power=True, mode="heat", temp=24, fan="auto"
    ).get_raw_timings()
    assert last == expected


async def test_swing_modes_map_to_v_and_h_flags(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
) -> None:
    """swing_mode='both' enables both vswing and hswing in the frame."""
    await _call(
        hass, climate_entity_id, SERVICE_SET_HVAC_MODE, {ATTR_HVAC_MODE: HVACMode.COOL}
    )
    await _call(
        hass, climate_entity_id, SERVICE_SET_SWING_MODE, {ATTR_SWING_MODE: SWING_BOTH}
    )

    last = mock_infrared_emitter_entity.send_command_calls[-1].get_raw_timings()
    expected = build_command(
        power=True, mode="cool", temp=21, fan="auto", vswing=True, hswing=True
    ).get_raw_timings()
    assert last == expected

    await _call(
        hass,
        climate_entity_id,
        SERVICE_SET_SWING_MODE,
        {ATTR_SWING_MODE: SWING_VERTICAL},
    )
    last = mock_infrared_emitter_entity.send_command_calls[-1].get_raw_timings()
    expected = build_command(
        power=True, mode="cool", temp=21, fan="auto", vswing=True, hswing=False
    ).get_raw_timings()
    assert last == expected


async def test_fan_mode_dispatches(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
) -> None:
    """Fan mode = numeric level passes through to the encoder."""
    await _call(
        hass, climate_entity_id, SERVICE_SET_HVAC_MODE, {ATTR_HVAC_MODE: HVACMode.COOL}
    )
    await _call(hass, climate_entity_id, SERVICE_SET_FAN_MODE, {ATTR_FAN_MODE: "3"})

    last = mock_infrared_emitter_entity.send_command_calls[-1].get_raw_timings()
    expected = build_command(
        power=True, mode="cool", temp=21, fan="3"
    ).get_raw_timings()
    assert last == expected


@pytest.mark.parametrize(
    ("preset", "encoder_kwargs"),
    [
        (PRESET_ECO, {"econo": True}),
        (PRESET_OUTDOOR_QUIET, {"outdoor_quiet": True}),
        (PRESET_INTELLIGENT_EYE, {"intelligent_eye": True}),
        (PRESET_ECO_OUTDOOR_QUIET, {"econo": True, "outdoor_quiet": True}),
        (PRESET_ECO_INTELLIGENT_EYE, {"econo": True, "intelligent_eye": True}),
        (
            PRESET_OUTDOOR_QUIET_INTELLIGENT_EYE,
            {"outdoor_quiet": True, "intelligent_eye": True},
        ),
        (
            PRESET_ALL,
            {"econo": True, "outdoor_quiet": True, "intelligent_eye": True},
        ),
    ],
)
async def test_preset_mode_routes_to_correct_protocol_flag(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
    preset: str,
    encoder_kwargs: dict[str, bool],
) -> None:
    """Each preset maps to exactly one protocol flag in the dispatched frame."""
    await _call(
        hass, climate_entity_id, SERVICE_SET_HVAC_MODE, {ATTR_HVAC_MODE: HVACMode.COOL}
    )
    await _call(
        hass, climate_entity_id, SERVICE_SET_PRESET_MODE, {ATTR_PRESET_MODE: preset}
    )

    last = mock_infrared_emitter_entity.send_command_calls[-1].get_raw_timings()
    expected = build_command(
        power=True, mode="cool", temp=21, fan="auto", **encoder_kwargs
    ).get_raw_timings()
    assert last == expected


async def test_preset_modes_are_mutually_exclusive(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
) -> None:
    """Switching from one preset to another clears the previous flag."""
    await _call(
        hass, climate_entity_id, SERVICE_SET_HVAC_MODE, {ATTR_HVAC_MODE: HVACMode.COOL}
    )
    await _call(
        hass, climate_entity_id, SERVICE_SET_PRESET_MODE, {ATTR_PRESET_MODE: PRESET_ECO}
    )
    await _call(
        hass,
        climate_entity_id,
        SERVICE_SET_PRESET_MODE,
        {ATTR_PRESET_MODE: PRESET_OUTDOOR_QUIET},
    )

    last = mock_infrared_emitter_entity.send_command_calls[-1].get_raw_timings()
    expected = build_command(
        power=True, mode="cool", temp=21, fan="auto", outdoor_quiet=True, econo=False
    ).get_raw_timings()
    assert last == expected
    assert (
        hass.states.get(climate_entity_id).attributes["preset_mode"]
        == PRESET_OUTDOOR_QUIET
    )


async def test_turn_off_dispatches_power_off_frame(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
) -> None:
    """Turning off sends a frame with power=False (mode field is incidental)."""
    await _call(
        hass, climate_entity_id, SERVICE_SET_HVAC_MODE, {ATTR_HVAC_MODE: HVACMode.COOL}
    )
    await _call(hass, climate_entity_id, SERVICE_TURN_OFF, {})

    last = mock_infrared_emitter_entity.send_command_calls[-1].get_raw_timings()
    expected = build_command(
        power=False, mode="cool", temp=21, fan="auto"
    ).get_raw_timings()
    assert last == expected
    assert hass.states.get(climate_entity_id).state == HVACMode.OFF


async def test_turn_on_after_off_defaults_to_cool(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    climate_entity_id: str,
) -> None:
    """turn_on from off defaults to cool."""
    await _call(hass, climate_entity_id, SERVICE_TURN_ON, {})
    last = mock_infrared_emitter_entity.send_command_calls[-1].get_raw_timings()
    expected = build_command(
        power=True, mode="cool", temp=21, fan="auto"
    ).get_raw_timings()
    assert last == expected
    assert hass.states.get(climate_entity_id).state == HVACMode.COOL
