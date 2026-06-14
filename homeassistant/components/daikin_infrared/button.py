"""Powerful (boost) button for the Daikin AC.

Pressing it sends a frame with `powerful=True` using the current climate +
switch state. The AC clears econo/outdoor_quiet/intelligent_eye when it
accepts Powerful, so the controller mirrors that and the switch entities
auto-refresh via the shared dispatcher signal.

Powerful itself is transient — the AC clears the bit after 20 min — so this
is modelled as a momentary Button rather than a Switch.
"""

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DaikinController, DaikinIRConfigEntry
from .const import DOMAIN, MANUFACTURER, MODEL

PARALLEL_UPDATES = 1


class DaikinIRPowerfulButton(ButtonEntity):
    """Fire one Powerful frame using the AC's current climate state."""

    _attr_has_entity_name = True
    _attr_translation_key = "powerful"

    def __init__(self, entry: DaikinIRConfigEntry) -> None:
        """Initialize the boost button."""
        self._entry = entry
        self._controller: DaikinController = entry.runtime_data.controller
        self._attr_unique_id = f"{entry.entry_id}_powerful"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )

    async def async_press(self) -> None:
        """Send the Powerful frame and update local state."""
        await self._controller.fire_powerful()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaikinIRConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Powerful button for this Daikin AC entry."""
    async_add_entities([DaikinIRPowerfulButton(entry)])
