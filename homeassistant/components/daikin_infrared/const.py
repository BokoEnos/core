"""Constants for the Daikin Infrared integration.

Protocol-level constants (modes, fan codes, variants, temp ranges) live in
the `daikin_ir_encoder` package and are re-exported here so the integration
has a single import surface.
"""

from daikin_ir_encoder import (
    FAN_SPEEDS,
    MODE_AUTO,
    MODE_COOL,
    MODE_DRY,
    MODE_FAN,
    MODE_HEAT,
    MODES,
    TEMP_RANGES,
    VARIANT_1FRAME,
    VARIANT_3FRAME,
    VARIANTS as _ENCODER_VARIANTS,
)

# Make VARIANTS a plain list — the encoder ships a tuple.
VARIANTS: list[str] = list(_ENCODER_VARIANTS)

# HA-specific constants
DOMAIN = "daikin_infrared"

MANUFACTURER = "Daikin"
MODEL = "AC (Infrared)"

SERVICE_SEND_COMMAND = "send_command"

CONF_EMITTER_ENTITY_ID = "emitter_entity_id"
CONF_VARIANT = "variant"

ATTR_POWER = "power"
ATTR_FAN_SPEED = "fan_speed"
ATTR_VSWING = "vswing"
ATTR_HSWING = "hswing"
ATTR_INTELLIGENT_EYE = "intelligent_eye"
ATTR_ECONO = "econo"
ATTR_OUTDOOR_QUIET = "outdoor_quiet"
ATTR_POWERFUL = "powerful"
ATTR_VARIANT = "variant"

__all__ = [
    "ATTR_ECONO",
    "ATTR_FAN_SPEED",
    "ATTR_HSWING",
    "ATTR_INTELLIGENT_EYE",
    "ATTR_OUTDOOR_QUIET",
    "ATTR_POWER",
    "ATTR_POWERFUL",
    "ATTR_VARIANT",
    "ATTR_VSWING",
    "CONF_EMITTER_ENTITY_ID",
    "CONF_VARIANT",
    "DOMAIN",
    "FAN_SPEEDS",
    "MANUFACTURER",
    "MODEL",
    "MODES",
    "MODE_AUTO",
    "MODE_COOL",
    "MODE_DRY",
    "MODE_FAN",
    "MODE_HEAT",
    "SERVICE_SEND_COMMAND",
    "TEMP_RANGES",
    "VARIANTS",
    "VARIANT_1FRAME",
    "VARIANT_3FRAME",
]
