"""Unit tests for :mod:`src.bit_utils`."""

from __future__ import annotations

import numpy as np
import pytest

from src.bit_utils import (
    bits_to_int,
    bits_to_text,
    clear_lsb,
    embed_bit,
    embed_bits_vectorised,
    extract_lsb,
    extract_lsbs_vectorised,
    int_to_bits,
    set_lsb,
    text_to_bits,
)


# ---------------------------------------------------------------------------
# text <-> bits
# ---------------------------------------------------------------------------
class TestTextBitConversion:
    def test_ascii_round_trip(self) -> None:
        original = "Hello, world!"
        bits = text_to_bits(original)
        assert bits.dtype == np.uint8
        assert bits.size == 8 * len(original.encode("utf-8"))
        assert bits_to_text(bits) == original

    def test_unicode_round_trip(self) -> None:
        original = "café — 日本語 — Ω"
        bits = text_to_bits(original)
        assert bits_to_text(bits) == original

    def test_empty_string(self) -> None:
        bits = text_to_bits("")
        assert bits.size == 0
        assert bits_to_text(bits) == ""

    def test_letter_a_specific_bits(self) -> None:
        # 'A' = 0x41 = 0100_0001
        bits = text_to_bits("A").tolist()
        assert bits == [0, 1, 0, 0, 0, 0, 0, 1]

    def test_bits_to_text_rejects_misaligned_length(self) -> None:
        misaligned = np.array([1, 0, 1, 0, 1, 0, 1], dtype=np.uint8)
        with pytest.raises(ValueError):
            bits_to_text(misaligned)


# ---------------------------------------------------------------------------
# integer <-> bits
# ---------------------------------------------------------------------------
class TestIntBitConversion:
    @pytest.mark.parametrize(
        "value, width, expected",
        [
            (0, 8, [0, 0, 0, 0, 0, 0, 0, 0]),
            (1, 8, [0, 0, 0, 0, 0, 0, 0, 1]),
            (255, 8, [1, 1, 1, 1, 1, 1, 1, 1]),
            (0x5354, 16, [0, 1, 0, 1, 0, 0, 1, 1, 0, 1, 0, 1, 0, 1, 0, 0]),
        ],
    )
    def test_int_to_bits_known(
        self, value: int, width: int, expected: list[int]
    ) -> None:
        bits = int_to_bits(value, width).tolist()
        assert bits == expected

    @pytest.mark.parametrize("value", [0, 1, 0xFF, 0x5354, 0xCAFE, 2**31 - 1])
    def test_round_trip(self, value: int) -> None:
        width = max(1, value.bit_length()) if value > 0 else 1
        # use a wider field to make sure padding is preserved
        width = max(width, 32)
        bits = int_to_bits(value, width)
        assert bits_to_int(bits) == value

    def test_value_too_large(self) -> None:
        with pytest.raises(ValueError):
            int_to_bits(256, 8)

    def test_negative_value(self) -> None:
        with pytest.raises(ValueError):
            int_to_bits(-1, 8)

    def test_invalid_width(self) -> None:
        with pytest.raises(ValueError):
            int_to_bits(1, 0)


# ---------------------------------------------------------------------------
# Manual LSB primitives (scalar)
# ---------------------------------------------------------------------------
class TestScalarLSBPrimitives:
    def test_clear_lsb_examples(self) -> None:
        assert clear_lsb(0b10110101) == 0b10110100
        assert clear_lsb(0b00000001) == 0b00000000
        assert clear_lsb(0b11111111) == 0b11111110
        assert clear_lsb(0b00000000) == 0b00000000

    def test_clear_lsb_preserves_high_bits(self) -> None:
        for value in range(256):
            assert (clear_lsb(value) & 0x01) == 0
            assert (clear_lsb(value) & 0xFE) == (value & 0xFE)

    def test_set_lsb_zero_then_one(self) -> None:
        assert set_lsb(0b10110101, 0) == 0b10110100
        assert set_lsb(0b10110100, 1) == 0b10110101

    def test_set_lsb_idempotent(self) -> None:
        for value in range(256):
            for bit in (0, 1):
                modified = set_lsb(value, bit)
                # The high seven bits must be preserved.
                assert (modified & 0xFE) == (value & 0xFE)
                # The new LSB must equal `bit`.
                assert (modified & 0x01) == bit

    def test_set_lsb_rejects_invalid_bit(self) -> None:
        with pytest.raises(ValueError):
            set_lsb(0, 2)

    def test_embed_bit_alias(self) -> None:
        for v in (0, 1, 100, 255):
            for b in (0, 1):
                assert embed_bit(v, b) == set_lsb(v, b)

    def test_extract_lsb_inverts_set_lsb(self) -> None:
        for value in (0, 1, 47, 128, 255):
            for bit in (0, 1):
                assert extract_lsb(set_lsb(value, bit)) == bit


# ---------------------------------------------------------------------------
# Manual LSB primitives (vectorised)
# ---------------------------------------------------------------------------
class TestVectorisedLSB:
    def test_embed_bits_round_trip(self) -> None:
        rng = np.random.default_rng(42)
        pixels = rng.integers(0, 256, size=1024, dtype=np.uint8)
        bits = rng.integers(0, 2, size=1024, dtype=np.uint8)
        modified = embed_bits_vectorised(pixels, bits)
        # High seven bits are preserved.
        np.testing.assert_array_equal(modified & 0xFE, pixels & 0xFE)
        # LSBs equal the embedded bits.
        np.testing.assert_array_equal(modified & 0x01, bits)
        # Extraction round-trip.
        np.testing.assert_array_equal(extract_lsbs_vectorised(modified), bits)

    def test_embed_bits_shape_mismatch(self) -> None:
        with pytest.raises(ValueError):
            embed_bits_vectorised(
                np.zeros(10, dtype=np.uint8),
                np.zeros(11, dtype=np.uint8),
            )
