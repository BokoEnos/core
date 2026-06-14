"""Climate entity for a Daikin AC controlled over IR.

State is **assumed** — IR is one-way, so the entity reflects what HA last issued,
not what the AC actually is. Every setter mutates the shared DaikinController
and transmits a full frame.

Preset slot maps to ONE of Daikin's mutually-exclusive feature flags:
    PRESET_ECO              → econo
    PRESET_OUTDOOR_QUIET    → outdoor_quiet
    PRESET_INTELLIGENT_EYE  → intelligent_eye
    PRESET_NONE             → all three cleared

HA's climate card only supports a single preset pill, so the three features
are mutually exclusive here. Use `daikin_infrared.send_command` to combine.

Powerful (boost) is a separate button entity. When pressed it clears all
three feature flags on the AC; this entity listens for that and resets
preset_mode to None to stay consistent.
"""

from contextlib import suppress
from typing import Any

from homeassistant.components.climate import (
    FAN_AUTO,
    PRESET_ECO,
    PRESET_NONE,
    SWING_BOTH,
    SWING_HORIZONTAL,
    SWING_OFF,
    SWING_VERTICAL,
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import DaikinController, DaikinIRConfigEntry, signal_state_updated
from .const import (
    DOMAIN,
    MANUFACTURER,
    MODE_AUTO,
    MODE_COOL,
    MODE_DRY,
    MODE_FAN,
    MODE_HEAT,
    MODEL,
)

PARALLEL_UPDATES = 0

_HVAC_MODES: list[HVACMode] = [
    HVACMode.OFF,
    HVACMode.COOL,
    HVACMode.HEAT,
    HVACMode.AUTO,
    HVACMode.DRY,
    HVACMode.FAN_ONLY,
]

_HVAC_TO_DAIKIN: dict[HVACMode, str] = {
    HVACMode.COOL: MODE_COOL,
    HVACMode.HEAT: MODE_HEAT,
    HVACMode.AUTO: MODE_AUTO,
    HVACMode.DRY: MODE_DRY,
    HVACMode.FAN_ONLY: MODE_FAN,
}
_DAIKIN_TO_HVAC: dict[str, HVACMode] = {v: k for k, v in _HVAC_TO_DAIKIN.items()}

_FAN_MODES: list[str] = ["1", "2", "3", "4", "5", FAN_AUTO, "night", "comfort"]

_SWING_MODES: list[str] = [SWING_OFF, SWING_VERTICAL, SWING_HORIZONTAL, SWING_BOTH]
_SWING_FROM_FLAGS: dict[tuple[bool, bool], str] = {
    (False, False): SWING_OFF,
    (True, False): SWING_VERTICAL,
    (False, True): SWING_HORIZONTAL,
    (True, True): SWING_BOTH,
}

PRESET_OUTDOOR_QUIET = "outdoor_quiet"
PRESET_INTELLIGENT_EYE = "intelligent_eye"
PRESET_ECO_OUTDOOR_QUIET = "eco_outdoor_quiet"
PRESET_ECO_INTELLIGENT_EYE = "eco_intelligent_eye"
PRESET_OUTDOOR_QUIET_INTELLIGENT_EYE = "outdoor_quiet_intelligent_eye"
PRESET_ALL = "eco_outdoor_quiet_intelligent_eye"

# Preset value → (econo, outdoor_quiet, intelligent_eye). All 2³ combinations
# enumerated so the single-select dropdown can express any combo.
_PRESET_FLAGS: dict[str, tuple[bool, bool, bool]] = {
    PRESET_NONE: (False, False, False),
    PRESET_ECO: (True, False, False),
    PRESET_OUTDOOR_QUIET: (False, True, False),
    PRESET_INTELLIGENT_EYE: (False, False, True),
    PRESET_ECO_OUTDOOR_QUIET: (True, True, False),
    PRESET_ECO_INTELLIGENT_EYE: (True, False, True),
    PRESET_OUTDOOR_QUIET_INTELLIGENT_EYE: (False, True, True),
    PRESET_ALL: (True, True, True),
}

_PRESET_MODES: list[str] = list(_PRESET_FLAGS)
_FLAGS_TO_PRESET: dict[tuple[bool, bool, bool], str] = {
    v: k for k, v in _PRESET_FLAGS.items()
}


class DaikinIRClimate(ClimateEntity, RestoreEntity):
    """Assumed-state Climate entity transmitting one IR frame per change."""

    _attr_assumed_state = True
    _attr_has_entity_name = True
    _attr_name = None
    _attr_translation_key = "daikin_infrared"
    _attr_should_poll = False
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 1.0
    _attr_min_temp = 10
    _attr_max_temp = 32
    _attr_hvac_modes = _HVAC_MODES
    _attr_fan_modes = _FAN_MODES
    _attr_swing_modes = _SWING_MODES
    _attr_preset_modes = _PRESET_MODES
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.SWING_MODE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, entry: DaikinIRConfigEntry) -> None:
        """Initialize the entity bound to a config entry."""
        self._entry = entry
        self._controller: DaikinController = entry.runtime_data.controller
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )
        self._attr_hvac_mode = HVACMode.OFF
        self._attr_target_temperature = 21
        self._attr_fan_mode = FAN_AUTO
        self._attr_swing_mode = SWING_OFF
        self._attr_preset_mode = PRESET_NONE

    async def async_added_to_hass(self) -> None:
        """Restore last assumed state and subscribe to controller-state updates."""
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None:
            with suppress(ValueError):
                self._attr_hvac_mode = HVACMode(state.state)
            attrs = state.attributes
            if (temp := attrs.get(ATTR_TEMPERATURE)) is not None:
                self._attr_target_temperature = int(temp)
            if (fan := attrs.get("fan_mode")) in _FAN_MODES:
                self._attr_fan_mode = fan
            if (swing := attrs.get("swing_mode")) in _SWING_MODES:
                self._attr_swing_mode = swing
            if (preset := attrs.get("preset_mode")) in _PRESET_MODES:
                self._attr_preset_mode = preset
        self._sync_controller()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                signal_state_updated(self._entry.entry_id),
                self._async_refresh_from_controller,
            )
        )

    def _sync_controller(self) -> None:
        """Push entity state into the shared controller."""
        hvac = self._attr_hvac_mode
        self._controller.power = hvac is not None and hvac != HVACMode.OFF
        if hvac is not None and hvac != HVACMode.OFF:
            self._controller.mode = _HVAC_TO_DAIKIN[hvac]
        self._controller.temp = int(self._attr_target_temperature or 21)
        self._controller.fan = self._attr_fan_mode or FAN_AUTO
        self._controller.vswing = self._attr_swing_mode in (SWING_VERTICAL, SWING_BOTH)
        self._controller.hswing = self._attr_swing_mode in (
            SWING_HORIZONTAL,
            SWING_BOTH,
        )
        (
            self._controller.econo,
            self._controller.outdoor_quiet,
            self._controller.intelligent_eye,
        ) = _PRESET_FLAGS.get(
            self._attr_preset_mode or PRESET_NONE, (False, False, False)
        )

    @callback
    def _async_refresh_from_controller(self) -> None:
        """Pull all state from the controller into this entity's attributes.

        Used when something outside the climate card mutates controller state:
        the Powerful button (clears econo/IE/quiet) and the
        `daikin_infrared.send_command` action (can change anything).
        """
        changed = False

        new_hvac = (
            HVACMode.OFF
            if not self._controller.power
            else _DAIKIN_TO_HVAC.get(self._controller.mode, self._attr_hvac_mode)
        )
        if new_hvac != self._attr_hvac_mode:
            self._attr_hvac_mode = new_hvac
            changed = True

        if int(self._controller.temp) != int(self._attr_target_temperature or 0):
            self._attr_target_temperature = int(self._controller.temp)
            changed = True

        if self._controller.fan != self._attr_fan_mode:
            self._attr_fan_mode = self._controller.fan
            changed = True

        new_swing = _SWING_FROM_FLAGS[
            (self._controller.vswing, self._controller.hswing)
        ]
        if new_swing != self._attr_swing_mode:
            self._attr_swing_mode = new_swing
            changed = True

        new_preset = _FLAGS_TO_PRESET[
            (
                self._controller.econo,
                self._controller.outdoor_quiet,
                self._controller.intelligent_eye,
            )
        ]
        if new_preset != self._attr_preset_mode:
            self._attr_preset_mode = new_preset
            changed = True

        if changed:
            self.async_write_ha_state()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Update mode (or power off) and dispatch."""
        self._attr_hvac_mode = hvac_mode
        self._sync_controller()
        await self._controller.send()
        self.async_write_ha_state()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Update target temp and dispatch."""
        if (temp := kwargs.get(ATTR_TEMPERATURE)) is not None:
            self._attr_target_temperature = int(temp)
        self._sync_controller()
        await self._controller.send()
        self.async_write_ha_state()

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Update fan and dispatch."""
        self._attr_fan_mode = fan_mode
        self._sync_controller()
        await self._controller.send()
        self.async_write_ha_state()

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        """Update vertical/horizontal swing and dispatch."""
        self._attr_swing_mode = swing_mode
        self._sync_controller()
        await self._controller.send()
        self.async_write_ha_state()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Switch to a different feature flag (or none) and dispatch."""
        self._attr_preset_mode = preset_mode
        self._sync_controller()
        await self._controller.send()
        self.async_write_ha_state()

    async def async_turn_on(self) -> None:
        """Resume the previous mode (or default to cool) and dispatch."""
        if self._attr_hvac_mode == HVACMode.OFF:
            self._attr_hvac_mode = HVACMode.COOL
        self._sync_controller()
        await self._controller.send()
        self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        """Power off the AC."""
        self._attr_hvac_mode = HVACMode.OFF
        self._sync_controller()
        await self._controller.send()
        self.async_write_ha_state()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaikinIRConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the climate entity for this Daikin AC entry."""
    async_add_entities([DaikinIRClimate(entry)])
