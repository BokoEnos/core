"""Adapter wrapping `daikin_ir_encoder` for the HA infrared abstraction.

The byte-level Daikin protocol synthesis lives in the standalone
`daikin_ir_encoder` PyPI package. This module only adds the thin
`InfraredCommand` wrapper Home Assistant's infrared platform expects.
"""

from daikin_ir_encoder import (
    CARRIER_HZ,
    VARIANT_3FRAME,
    build as _build_timings,
    build_state_frame,  # noqa: F401  re-exported for tests + memory parity
    encode_1frame,  # noqa: F401  re-exported for tests
    encode_3frame,  # noqa: F401  re-exported for tests
)
from infrared_protocols.commands import Command as InfraredCommand


class DaikinCommand(InfraredCommand):  # type: ignore[misc]
    """Pre-rendered Daikin IR command as raw timings at 38 kHz."""

    def __init__(self, timings: list[int]) -> None:
        """Store the synthesized timings."""
        super().__init__(modulation=CARRIER_HZ)
        self._timings = timings

    def get_raw_timings(self) -> list[int]:
        """Return the synthesized raw timings."""
        return self._timings


def build_command(
    *,
    power: bool = True,
    mode: str = "cool",
    temp: int = 21,
    fan: str = "auto",
    vswing: bool = False,
    hswing: bool = False,
    intelligent_eye: bool = False,
    econo: bool = False,
    outdoor_quiet: bool = False,
    powerful: bool = False,
    variant: str = VARIANT_3FRAME,
) -> DaikinCommand:
    """Build an IR command for the requested Daikin AC state."""
    return DaikinCommand(
        _build_timings(
            power=power,
            mode=mode,
            temp=temp,
            fan=fan,
            vswing=vswing,
            hswing=hswing,
            intelligent_eye=intelligent_eye,
            econo=econo,
            outdoor_quiet=outdoor_quiet,
            powerful=powerful,
            variant=variant,
        )
    )
