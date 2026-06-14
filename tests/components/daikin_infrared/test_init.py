"""Tests for the Daikin IR setup and `send_command` service."""

import pytest

from homeassistant.components.daikin_infrared.const import (
    ATTR_ECONO,
    ATTR_INTELLIGENT_EYE,
    ATTR_OUTDOOR_QUIET,
    ATTR_POWERFUL,
    CONF_EMITTER_ENTITY_ID,
    CONF_VARIANT,
    DOMAIN,
    SERVICE_SEND_COMMAND,
    VARIANT_1FRAME,
)
from homeassistant.components.daikin_infrared.encoder import (
    DaikinCommand,
    build_command,
)
from homeassistant.const import ATTR_DEVICE_ID, ATTR_MODE, ATTR_TEMPERATURE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr

from tests.common import MockConfigEntry
from tests.components.infrared.common import MockInfraredEmitterEntity


async def test_setup_registers_service_and_device(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
) -> None:
    """The entry registers a device in the registry and the service is available."""
    assert hass.services.has_service(DOMAIN, SERVICE_SEND_COMMAND)
    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get_device(
        identifiers={(DOMAIN, setup_daikin_infrared.entry_id)}
    )
    assert device is not None
    assert device.name == "Test AC"
    assert device.manufacturer == "Daikin"


async def test_send_command_dispatches_to_emitter(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    device_id: str,
) -> None:
    """The service resolves the device → entry → emitter and dispatches one frame."""
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND_COMMAND,
        {ATTR_DEVICE_ID: device_id, ATTR_MODE: "cool", ATTR_TEMPERATURE: 21},
        blocking=True,
    )

    assert len(mock_infrared_emitter_entity.send_command_calls) == 1
    command = mock_infrared_emitter_entity.send_command_calls[0]
    assert isinstance(command, DaikinCommand)
    assert command.modulation == 38000
    expected = build_command(mode="cool", temp=21).get_raw_timings()
    assert command.get_raw_timings() == expected


async def test_send_command_powerful_clears_econo_in_dispatched_frame(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    device_id: str,
) -> None:
    """`powerful=True` overrides econo/IE before encoding — verified end-to-end."""
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND_COMMAND,
        {
            ATTR_DEVICE_ID: device_id,
            ATTR_POWERFUL: True,
            ATTR_ECONO: True,
            ATTR_INTELLIGENT_EYE: True,
        },
        blocking=True,
    )

    expected = build_command(
        powerful=True, econo=True, intelligent_eye=True
    ).get_raw_timings()
    actual = mock_infrared_emitter_entity.send_command_calls[0].get_raw_timings()
    assert actual == expected


@pytest.mark.parametrize(
    ("mode", "temp"),
    [("cool", 17), ("heat", 31), ("auto", 17), ("auto", 31)],
)
async def test_send_command_rejects_temp_out_of_range(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    device_id: str,
    mode: str,
    temp: int,
) -> None:
    """Per-mode temperature ranges are enforced before encoding."""
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_COMMAND,
            {ATTR_DEVICE_ID: device_id, ATTR_MODE: mode, ATTR_TEMPERATURE: temp},
            blocking=True,
        )
    assert mock_infrared_emitter_entity.send_command_calls == []


async def test_send_command_dry_mode_skips_temp_range_check(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    device_id: str,
) -> None:
    """Dry mode has no temp range — the temp byte becomes the 0xC0 marker."""
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND_COMMAND,
        {ATTR_DEVICE_ID: device_id, ATTR_MODE: "dry", ATTR_TEMPERATURE: 21},
        blocking=True,
    )
    assert len(mock_infrared_emitter_entity.send_command_calls) == 1


async def test_send_command_uses_entry_variant(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
) -> None:
    """The protocol variant comes from the config entry, not the service call."""
    f1_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Single-frame AC",
        data={
            CONF_EMITTER_ENTITY_ID: "infrared.test_ir_emitter",
            CONF_VARIANT: VARIANT_1FRAME,
        },
        unique_id="Single-frame AC::infrared.test_ir_emitter",
    )
    f1_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(f1_entry.entry_id)
    await hass.async_block_till_done()

    dev_reg = dr.async_get(hass)
    f1_device = dev_reg.async_get_device(identifiers={(DOMAIN, f1_entry.entry_id)})
    assert f1_device is not None

    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND_COMMAND,
        {ATTR_DEVICE_ID: f1_device.id},
        blocking=True,
    )
    timings = mock_infrared_emitter_entity.send_command_calls[0].get_raw_timings()
    assert len(timings) == 320  # 1-frame variant edge count


async def test_send_command_syncs_climate_state(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    device_id: str,
    climate_entity_id: str,
) -> None:
    """Calling the action updates the climate card to reflect what was sent."""
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND_COMMAND,
        {
            ATTR_DEVICE_ID: device_id,
            ATTR_MODE: "heat",
            ATTR_TEMPERATURE: 23,
            ATTR_ECONO: True,
            ATTR_OUTDOOR_QUIET: True,
        },
        blocking=True,
    )

    state = hass.states.get(climate_entity_id)
    assert state.state == "heat"
    assert state.attributes["temperature"] == 23
    assert state.attributes["preset_mode"] == "eco_outdoor_quiet"


async def test_send_command_powerful_clears_preset_on_climate(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
    device_id: str,
    climate_entity_id: str,
) -> None:
    """Action with powerful=True clears the climate's preset (mirrors AC behaviour)."""
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND_COMMAND,
        {
            ATTR_DEVICE_ID: device_id,
            ATTR_POWERFUL: True,
            ATTR_ECONO: True,  # AC clears this when powerful is set
        },
        blocking=True,
    )

    state = hass.states.get(climate_entity_id)
    assert state.attributes["preset_mode"] == "none"


async def test_send_command_unknown_device_raises(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
) -> None:
    """A device_id that isn't in the registry surfaces a clear error."""
    with pytest.raises(ServiceValidationError, match="not found"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_COMMAND,
            {ATTR_DEVICE_ID: "does-not-exist"},
            blocking=True,
        )


async def test_send_command_non_daikin_device_raises(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
) -> None:
    """A device that belongs to another integration is rejected."""
    foreign_entry = MockConfigEntry(domain="other_integration")
    foreign_entry.add_to_hass(hass)
    dev_reg = dr.async_get(hass)
    foreign = dev_reg.async_get_or_create(
        config_entry_id=foreign_entry.entry_id,
        identifiers={("other_integration", "foreign-device")},
    )
    with pytest.raises(ServiceValidationError, match="not a daikin_infrared device"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_COMMAND,
            {ATTR_DEVICE_ID: foreign.id},
            blocking=True,
        )


async def test_two_devices_dispatch_to_their_own_emitters(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
) -> None:
    """A second entry binds to a different emitter; each device dispatches to its own."""
    from homeassistant.components.infrared import DATA_COMPONENT  # noqa: PLC0415

    second_emitter = MockInfraredEmitterEntity("bedroom_ir_emitter")
    await hass.data[DATA_COMPONENT].async_add_entities([second_emitter])
    # MockInfraredEmitterEntity's _attr_name collides with the first one, so HA
    # auto-suffixes the entity_id to _2.
    second_emitter_id = second_emitter.entity_id

    second_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Bedroom AC",
        data={CONF_EMITTER_ENTITY_ID: second_emitter_id},
        unique_id=f"Bedroom AC::{second_emitter_id}",
    )
    second_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second_entry.entry_id)
    await hass.async_block_till_done()

    dev_reg = dr.async_get(hass)
    second_device = dev_reg.async_get_device(
        identifiers={(DOMAIN, second_entry.entry_id)}
    )
    assert second_device is not None

    # Dispatch to the bedroom device only — first emitter should NOT receive anything.
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND_COMMAND,
        {ATTR_DEVICE_ID: second_device.id, ATTR_MODE: "heat", ATTR_TEMPERATURE: 22},
        blocking=True,
    )

    assert mock_infrared_emitter_entity.send_command_calls == []
    assert len(second_emitter.send_command_calls) == 1


async def test_unload_entry_keeps_service_while_others_loaded(
    hass: HomeAssistant,
    mock_infrared_emitter_entity: MockInfraredEmitterEntity,
    setup_daikin_infrared: MockConfigEntry,
) -> None:
    """Unloading one entry keeps the shared service registered."""
    assert hass.services.has_service(DOMAIN, SERVICE_SEND_COMMAND)
    assert await hass.config_entries.async_unload(setup_daikin_infrared.entry_id)
    await hass.async_block_till_done()
    # Service is registered in async_setup, not async_setup_entry — stays around.
    assert hass.services.has_service(DOMAIN, SERVICE_SEND_COMMAND)
