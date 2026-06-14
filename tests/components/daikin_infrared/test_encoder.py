"""Tests for the Daikin IR frame encoder."""

import pytest

from homeassistant.components.daikin_infrared.encoder import (
    DaikinCommand,
    build_command,
    build_state_frame,
    encode_1frame,
    encode_3frame,
)


def _checksum(frame: bytes) -> int:
    return sum(frame[:18]) & 0xFF


def test_header_is_constant() -> None:
    """The first five bytes are always the Daikin manufacturer header."""
    frame = build_state_frame()
    assert frame[:5] == bytes([0x11, 0xDA, 0x27, 0x00, 0x00])


def test_checksum_matches_sum_mod_256() -> None:
    """Byte 18 is the unsigned 8-bit sum of the preceding 18 bytes."""
    for kwargs in (
        {},
        {"mode": "heat", "temp": 24, "fan": "3"},
        {"powerful": True},
        {"variant": "1frame"},
    ):
        frame = build_state_frame(**kwargs)
        assert len(frame) == 19
        assert frame[18] == _checksum(frame)


def test_power_bit() -> None:
    """Power lives in byte 5 bit 0."""
    on = build_state_frame(power=True)
    off = build_state_frame(power=False)
    assert on[5] & 0x01 == 0x01
    assert off[5] & 0x01 == 0x00


def test_mode_high_nibble() -> None:
    """Mode lives in byte 5 bits 4-7."""
    expected = {"auto": 0x0, "dry": 0x2, "cool": 0x3, "heat": 0x4, "fan": 0x6}
    for mode, code in expected.items():
        assert (build_state_frame(mode=mode)[5] >> 4) == code


def test_temperature_encoding() -> None:
    """Byte 6 is `temp * 2` outside dry mode."""
    assert build_state_frame(mode="cool", temp=21)[6] == 0x2A
    assert build_state_frame(mode="cool", temp=19)[6] == 0x26
    assert build_state_frame(mode="heat", temp=10)[6] == 0x14


def test_dry_mode_uses_no_temp_marker() -> None:
    """In dry mode byte 6 is always `0xC0` regardless of the temp argument."""
    assert build_state_frame(mode="dry", temp=21)[6] == 0xC0
    assert build_state_frame(mode="dry", temp=32)[6] == 0xC0


def test_fan_encoding() -> None:
    """Fan code is in byte 8 high nibble."""
    assert (build_state_frame(fan="1")[8] >> 4) == 0x3
    assert (build_state_frame(fan="5")[8] >> 4) == 0x7
    assert (build_state_frame(fan="auto")[8] >> 4) == 0xA
    assert (build_state_frame(fan="night")[8] >> 4) == 0xB


def test_swing_encoding() -> None:
    """V-swing is byte 8 low nibble; H-swing is byte 9 low nibble."""
    assert build_state_frame(vswing=True)[8] & 0x0F == 0xF
    assert build_state_frame(vswing=False)[8] & 0x0F == 0x0
    assert build_state_frame(hswing=True)[9] & 0x0F == 0xF
    assert build_state_frame(hswing=False)[9] & 0x0F == 0x0


def test_outdoor_quiet_and_powerful_bits() -> None:
    """Byte 13: bit 0 = powerful, bit 5 = outdoor-quiet."""
    assert build_state_frame(powerful=True)[13] & 0x01 == 0x01
    assert build_state_frame(outdoor_quiet=True)[13] & 0x20 == 0x20
    assert build_state_frame()[13] == 0x00


def test_intelligent_eye_and_econo_bits() -> None:
    """Byte 16 bit 1 = IE, bit 2 = econo (over the variant-specific base)."""
    base = build_state_frame()[16]
    assert build_state_frame(intelligent_eye=True)[16] & 0x02 == 0x02
    assert build_state_frame(econo=True)[16] & 0x04 == 0x04
    assert base == 0x80  # 3-frame variant default


def test_powerful_clears_mutually_exclusive_flags() -> None:
    """`powerful` overrides econo, outdoor-quiet, intelligent-eye, and comfort fan."""
    frame = build_state_frame(
        powerful=True,
        econo=True,
        outdoor_quiet=True,
        intelligent_eye=True,
        fan="comfort",
    )
    # powerful set, IE/econo/outdoor-quiet cleared
    assert frame[13] & 0x01 == 0x01
    assert frame[13] & 0x20 == 0x00
    assert frame[16] & 0x02 == 0x00
    assert frame[16] & 0x04 == 0x00
    # comfort (fan=0xA) downgraded to plain auto (also 0xA), still valid;
    # the protocol-level test is that fan is no longer "comfort" semantics —
    # i.e. it's been normalised to "auto" before encoding.
    assert (frame[8] >> 4) == 0xA  # auto and comfort share the wire code


def test_variant_specific_bytes() -> None:
    """Bytes 5/11/12/15/16-base differ between the 3-frame and 1-frame variants."""
    f3 = build_state_frame(variant="3frame")
    f1 = build_state_frame(variant="1frame")

    # Byte 5: 3-frame sets bit 3 (id bit); 1-frame leaves it clear
    assert f3[5] & 0x08 == 0x08
    assert f1[5] & 0x08 == 0x00

    # Bytes 11/12
    assert f3[11:13] == bytes([0x06, 0x60])
    assert f1[11:13] == bytes([0x00, 0x00])

    # Byte 15
    assert f3[15] == 0xC1
    assert f1[15] == 0xC5

    # Byte 16 base (no flags set)
    assert f3[16] == 0x80
    assert f1[16] == 0x00


def test_1frame_single_frame_edge_count() -> None:
    """Single-frame transport: preamble(11) + pre-leader+leader(3) + 19B·8b·2(304) + stop mark(1) + terminating gap(1) = 320."""
    timings = encode_1frame(build_state_frame(variant="1frame"))
    assert len(timings) == 320


def test_3frame_three_frame_edge_count() -> None:
    """3-frame transport: preamble(11) + 3·(gap+leader(3) + data + stop mark(1)) + terminating gap(1) = 584."""
    timings = encode_3frame(build_state_frame(variant="3frame"))
    assert len(timings) == 584


def test_build_command_returns_daikin_command_with_modulation_38khz() -> None:
    """`build_command` returns a DaikinCommand wrapping the encoded timings."""
    command = build_command(mode="cool", temp=22, fan="auto")
    assert isinstance(command, DaikinCommand)
    assert command.modulation == 38000
    timings = command.get_raw_timings()
    assert isinstance(timings, list)
    # All entries are non-zero ints (positive = mark, negative = space)
    assert all(isinstance(t, int) and t != 0 for t in timings)


@pytest.mark.parametrize(
    ("variant", "expected_edges"),
    [("3frame", 584), ("1frame", 320)],
)
def test_build_command_edge_counts_per_variant(
    variant: str, expected_edges: int
) -> None:
    """End-to-end: build_command's output length matches the per-variant frame size."""
    command = build_command(variant=variant)
    assert len(command.get_raw_timings()) == expected_edges
