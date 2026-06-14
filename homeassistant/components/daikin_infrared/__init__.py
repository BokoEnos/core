"""Daikin AC IR integration — each config entry is one AC device.

Per AC, the integration exposes:
- A climate entity with mode/temp/fan/swing and a preset slot for one of
  Econo / Outdoor unit quiet / Intelligent Eye (mutually exclusive — HA's
  climate card only supports a single preset pill)
- A Powerful button (boost) that fires using the current climate state and
  clears the preset on the AC side
- A `daikin_infrared.send_command` action — the escape hatch for combining
  econo + outdoor_quiet + intelligent_eye at once
"""

from dataclasses import dataclass

import voluptuous as vol

from homeassistant.components import infrared
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID, ATTR_MODE, ATTR_TEMPERATURE, Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType

from .const import (
    ATTR_ECONO,
    ATTR_FAN_SPEED,
    ATTR_HSWING,
    ATTR_INTELLIGENT_EYE,
    ATTR_OUTDOOR_QUIET,
    ATTR_POWER,
    ATTR_POWERFUL,
    ATTR_VSWING,
    CONF_EMITTER_ENTITY_ID,
    CONF_VARIANT,
    DOMAIN,
    FAN_SPEEDS,
    MANUFACTURER,
    MODE_COOL,
    MODEL,
    MODES,
    SERVICE_SEND_COMMAND,
    TEMP_RANGES,
    VARIANT_3FRAME,
)
from .encoder import build_command

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [Platform.BUTTON, Platform.CLIMATE]


def signal_state_updated(entry_id: str) -> str:
    """Dispatcher signal fired when the controller's state changes.

    The climate entity listens to this so it can reset its preset_mode to
    None after the Powerful button clears econo/outdoor-quiet/intelligent-eye
    (matching the AC's own behaviour).
    """
    return f"{DOMAIN}_state_updated_{entry_id}"


@dataclass(slots=True)
class DaikinController:
    """Shared mutable AC state plus a `send()` that transmits a full frame.

    Each entity (climate, switches, button) updates the relevant fields here
    on a user action and then calls `send()`. This keeps the wire frame in
    sync with the union of all UI controls.
    """

    hass: HomeAssistant
    emitter_entity_id: str
    variant: str
    entry_id: str

    power: bool = False
    mode: str = MODE_COOL
    temp: int = 21
    fan: str = "auto"
    vswing: bool = False
    hswing: bool = False
    econo: bool = False
    outdoor_quiet: bool = False
    intelligent_eye: bool = False

    async def send(self) -> None:
        """Transmit the current state as one Daikin frame."""
        cmd = build_command(
            power=self.power,
            mode=self.mode,
            temp=self.temp,
            fan=self.fan,
            vswing=self.vswing,
            hswing=self.hswing,
            econo=self.econo,
            outdoor_quiet=self.outdoor_quiet,
            intelligent_eye=self.intelligent_eye,
            variant=self.variant,
        )
        await infrared.async_send_command(self.hass, self.emitter_entity_id, cmd)
        async_dispatcher_send(self.hass, signal_state_updated(self.entry_id))

    async def fire_powerful(self) -> None:
        """Transmit a Powerful frame using current climate state.

        The AC clears econo/outdoor_quiet/intelligent_eye when it accepts
        Powerful — mirror that locally and notify subscribers so their UI
        states match reality.
        """
        cmd = build_command(
            power=self.power,
            mode=self.mode,
            temp=self.temp,
            fan=self.fan,
            vswing=self.vswing,
            hswing=self.hswing,
            powerful=True,  # encoder forces econo/IE/quiet to False internally
            variant=self.variant,
        )
        await infrared.async_send_command(self.hass, self.emitter_entity_id, cmd)
        self.econo = False
        self.outdoor_quiet = False
        self.intelligent_eye = False
        async_dispatcher_send(self.hass, signal_state_updated(self.entry_id))


@dataclass(slots=True)
class DaikinIRData:
    """Per-entry runtime data."""

    controller: DaikinController


type DaikinIRConfigEntry = ConfigEntry[DaikinIRData]


SEND_COMMAND_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional(ATTR_POWER, default=True): cv.boolean,
        vol.Optional(ATTR_MODE, default="cool"): vol.In(MODES),
        vol.Optional(ATTR_TEMPERATURE, default=21): vol.All(
            vol.Coerce(int), vol.Range(min=10, max=32)
        ),
        vol.Optional(ATTR_FAN_SPEED, default="auto"): vol.In(FAN_SPEEDS),
        vol.Optional(ATTR_VSWING, default=False): cv.boolean,
        vol.Optional(ATTR_HSWING, default=False): cv.boolean,
        vol.Optional(ATTR_INTELLIGENT_EYE, default=False): cv.boolean,
        vol.Optional(ATTR_ECONO, default=False): cv.boolean,
        vol.Optional(ATTR_OUTDOOR_QUIET, default=False): cv.boolean,
        vol.Optional(ATTR_POWERFUL, default=False): cv.boolean,
    }
)


@callback
def _resolve_entry(call: ServiceCall) -> DaikinIRConfigEntry:
    """Resolve the daikin_infrared config entry bound to the targeted device."""
    device_id: str = call.data[ATTR_DEVICE_ID]
    dev_reg = dr.async_get(call.hass)
    device = dev_reg.async_get(device_id)
    if device is None:
        raise ServiceValidationError(
            f"Device {device_id!r} not found in the device registry"
        )

    for entry_id in device.config_entries:
        entry = call.hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            continue
        if entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(
                f"Daikin IR config entry {entry.title!r} is not loaded"
            )
        return entry

    raise ServiceValidationError(
        f"Device {device_id!r} is not a daikin_infrared device"
    )


async def _handle_send_command(call: ServiceCall) -> None:
    """Build and dispatch a Daikin frame from explicit field values.

    After sending, the controller state is updated and a dispatcher signal
    fires so the climate card reflects what was just sent — no UI drift.
    Powerful auto-clears econo/IE/quiet (the AC enforces this); the
    controller is updated to match.
    """
    entry = _resolve_entry(call)
    ctrl = entry.runtime_data.controller

    mode = call.data[ATTR_MODE]
    temp = call.data[ATTR_TEMPERATURE]
    if (rng := TEMP_RANGES.get(mode)) is not None and not rng[0] <= temp <= rng[1]:
        raise ServiceValidationError(
            f"Temperature {temp}°C is outside the valid range "
            f"{rng[0]}–{rng[1]}°C for mode {mode!r}"
        )

    powerful = call.data[ATTR_POWERFUL]
    # Mutual exclusion: powerful clears the other three on the AC, so mirror
    # that locally up-front. Encoder enforces the same rule on the wire.
    econo = call.data[ATTR_ECONO] and not powerful
    outdoor_quiet = call.data[ATTR_OUTDOOR_QUIET] and not powerful
    intelligent_eye = call.data[ATTR_INTELLIGENT_EYE] and not powerful

    command = build_command(
        power=call.data[ATTR_POWER],
        mode=mode,
        temp=temp,
        fan=call.data[ATTR_FAN_SPEED],
        vswing=call.data[ATTR_VSWING],
        hswing=call.data[ATTR_HSWING],
        intelligent_eye=intelligent_eye,
        econo=econo,
        outdoor_quiet=outdoor_quiet,
        powerful=powerful,
        variant=ctrl.variant,
    )

    await infrared.async_send_command(
        call.hass,
        ctrl.emitter_entity_id,
        command,
        context=call.context,
    )

    # Sync the controller to what was sent and notify subscribers.
    ctrl.power = call.data[ATTR_POWER]
    ctrl.mode = mode
    ctrl.temp = temp
    ctrl.fan = call.data[ATTR_FAN_SPEED]
    ctrl.vswing = call.data[ATTR_VSWING]
    ctrl.hswing = call.data[ATTR_HSWING]
    ctrl.econo = econo
    ctrl.outdoor_quiet = outdoor_quiet
    ctrl.intelligent_eye = intelligent_eye
    async_dispatcher_send(call.hass, signal_state_updated(entry.entry_id))


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the send_command service once for the integration."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_COMMAND,
        _handle_send_command,
        schema=SEND_COMMAND_SCHEMA,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: DaikinIRConfigEntry) -> bool:
    """Set up a Daikin AC device from a config entry."""
    entry.runtime_data = DaikinIRData(
        controller=DaikinController(
            hass=hass,
            emitter_entity_id=entry.data[CONF_EMITTER_ENTITY_ID],
            variant=entry.data.get(CONF_VARIANT, VARIANT_3FRAME),
            entry_id=entry.entry_id,
        )
    )

    dev_reg = dr.async_get(hass)
    dev_reg.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer=MANUFACTURER,
        model=MODEL,
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DaikinIRConfigEntry) -> bool:
    """Unload all platforms of this AC. Service stays registered."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
