"""Integration tests for :mod:`src.encoder` + :mod:`src.decoder`."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from src import HEADER_OVERHEAD_BITS
from src.decoder import decode
from src.encoder import build_payload, compute_capacity_bits, encode
from src.exceptions import (
    CapacityError,
    InvalidHeaderError,
    InvalidImageError,
)
from src.image_io import load_image, save_image


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def random_image() -> np.ndarray:
    """A reasonably-sized random RGB image (64 x 64 = 12 288 LSB bits)."""
    rng = np.random.default_rng(123)
    return rng.integers(0, 256, size=(64, 64, 3), dtype=np.uint8)


@pytest.fixture
def tiny_image() -> np.ndarray:
    """A 4x4 image with only 48 LSB bits -- below the 64-bit header overhead."""
    return np.zeros((4, 4, 3), dtype=np.uint8)


# ---------------------------------------------------------------------------
# Encoder / decoder round trips
# ---------------------------------------------------------------------------
class TestRoundTrip:
    @pytest.mark.parametrize(
        "message",
        [
            "Hello, World!",
            "Steganography 101",
            "café — 日本語 — Ω",
            "x" * 500,
            "",   # empty message edge case
            "Multi\nline\nmessage\twith\ttabs",
        ],
    )
    def test_encode_decode_round_trip(
        self, random_image: np.ndarray, message: str
    ) -> None:
        stego = encode(random_image, message)
        # Cover image must NOT be mutated.
        assert stego is not random_image
        recovered = decode(stego)
        assert recovered == message

    def test_round_trip_preserves_high_bits(
        self, random_image: np.ndarray
    ) -> None:
        stego = encode(random_image, "secret")
        # Only LSBs are allowed to differ -- the seven high bits are sacred.
        np.testing.assert_array_equal(
            random_image & np.uint8(0xFE),
            stego & np.uint8(0xFE),
        )

    def test_disk_round_trip(
        self, random_image: np.ndarray, tmp_path: Path
    ) -> None:
        stego = encode(random_image, "persistent secret")
        out = tmp_path / "stego.png"
        save_image(stego, out)
        reloaded = load_image(out)
        assert decode(reloaded) == "persistent secret"


# ---------------------------------------------------------------------------
# Header / payload assembly
# ---------------------------------------------------------------------------
class TestPayloadAssembly:
    def test_payload_length(self) -> None:
        message = "abc"  # 3 ASCII bytes -> 24 bits
        payload = build_payload(message)
        assert payload.size == HEADER_OVERHEAD_BITS + 24

    def test_empty_message_payload_is_only_header(self) -> None:
        payload = build_payload("")
        assert payload.size == HEADER_OVERHEAD_BITS

    def test_payload_contains_magic_at_start(self) -> None:
        from src import MAGIC, MAGIC_BITS
        from src.bit_utils import bits_to_int

        payload = build_payload("anything")
        magic = bits_to_int(payload[:MAGIC_BITS])
        assert magic == MAGIC


# ---------------------------------------------------------------------------
# Capacity & error handling
# ---------------------------------------------------------------------------
class TestCapacityHandling:
    def test_compute_capacity_bits(self, random_image: np.ndarray) -> None:
        # 64 * 64 * 3 = 12 288
        assert compute_capacity_bits(random_image) == 12_288

    def test_capacity_overflow_raises(self, tiny_image: np.ndarray) -> None:
        # 4x4x3 = 48 LSB bits, less than the 64-bit header overhead alone.
        with pytest.raises(CapacityError):
            encode(tiny_image, "anything")

    def test_capacity_overflow_long_message(
        self, random_image: np.ndarray
    ) -> None:
        capacity = compute_capacity_bits(random_image)
        # Build a message strictly larger than the available capacity.
        oversized = "A" * (capacity // 8 + 16)
        with pytest.raises(CapacityError) as exc_info:
            encode(random_image, oversized)
        assert exc_info.value.required_bits > exc_info.value.available_bits

    def test_invalid_image_dtype(self) -> None:
        bad = np.zeros((10, 10, 3), dtype=np.float32)
        with pytest.raises(InvalidImageError):
            encode(bad, "x")  # type: ignore[arg-type]

    def test_invalid_image_shape(self) -> None:
        bad = np.zeros((10, 10), dtype=np.uint8)  # missing channel axis
        with pytest.raises(InvalidImageError):
            encode(bad, "x")


# ---------------------------------------------------------------------------
# Decoder failure modes
# ---------------------------------------------------------------------------
class TestDecoderFailures:
    def test_clean_image_raises_invalid_header(
        self, random_image: np.ndarray
    ) -> None:
        # A random image is overwhelmingly unlikely to start with the magic.
        with pytest.raises(InvalidHeaderError):
            decode(random_image)

    def test_corrupted_terminator_detected(
        self, random_image: np.ndarray
    ) -> None:
        message = "secret message"
        stego = encode(random_image, message)
        # The terminator lives in the LSBs of the bytes immediately after
        # the message body.  Total payload bits = 16 (magic) + 32 (length)
        # + 8 * len(message_utf8) + 16 (terminator).  Flipping the LSB of
        # any byte inside the terminator window must be detected.
        payload_size = HEADER_OVERHEAD_BITS + 8 * len(message.encode("utf-8"))
        terminator_byte_index = payload_size - 1   # last bit of terminator
        corrupted = stego.copy()
        flat = corrupted.flatten()
        flat[terminator_byte_index] ^= np.uint8(0x01)
        corrupted = flat.reshape(stego.shape)
        with pytest.raises(InvalidHeaderError):
            decode(corrupted)

    def test_image_too_small_for_header(self) -> None:
        # 1x1x3 = 3 bits -- less than even the 16-bit magic.
        too_small = np.zeros((1, 1, 3), dtype=np.uint8)
        with pytest.raises(InvalidHeaderError):
            decode(too_small)
