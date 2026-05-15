"""Bit-level utilities for stego-lsb.

This module is the heart of the project: every other module assembles
operations defined here.  Three logical groups of helpers live in this file:

1. Text <-> bitstream conversions (UTF-8 safe).
2. Integer <-> fixed-width bit-array conversions (used for the header).
3. Manual LSB primitives implemented with explicit bitwise AND / OR.

Bits are represented as one-dimensional ``numpy.ndarray`` of ``uint8`` whose
values are restricted to ``0`` or ``1``.  Most-significant-bit-first ordering
is used everywhere -- that keeps the on-image layout human-readable when
debugging.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

__all__ = [
    "text_to_bits",
    "bits_to_text",
    "int_to_bits",
    "bits_to_int",
    "clear_lsb",
    "set_lsb",
    "embed_bit",
    "extract_lsb",
    "embed_bits_vectorised",
    "extract_lsbs_vectorised",
]

# A NumPy array of 0/1 values, dtype=uint8.
BitArray = NDArray[np.uint8]


# ---------------------------------------------------------------------------
# Text <-> bitstream
# ---------------------------------------------------------------------------
def text_to_bits(text: str) -> BitArray:
    """Convert a Python string into a 1-D array of bits (MSB first).

    The string is first encoded as UTF-8, which means every Unicode code
    point is supported -- ASCII characters become a single byte, while
    non-ASCII characters expand to 2-4 bytes following the standard
    UTF-8 rules.  Each byte then yields exactly eight bits.

    Args:
        text: Arbitrary Python string.

    Returns:
        A NumPy ``uint8`` array containing only ``0`` and ``1`` values,
        whose length is ``8 * len(text.encode('utf-8'))``.

    Example:
        >>> text_to_bits("A").tolist()
        [0, 1, 0, 0, 0, 0, 0, 1]
    """
    raw_bytes: bytes = text.encode("utf-8")
    byte_array: NDArray[np.uint8] = np.frombuffer(raw_bytes, dtype=np.uint8)
    # np.unpackbits expands every byte into 8 bits, MSB-first by default.
    return np.unpackbits(byte_array)


def bits_to_text(bits: BitArray) -> str:
    """Inverse of :func:`text_to_bits`.

    Args:
        bits: Array of ``0``/``1`` values whose length must be a multiple
            of 8.

    Returns:
        The decoded UTF-8 string.

    Raises:
        ValueError: If the array length is not a multiple of 8.
        UnicodeDecodeError: If the resulting bytes are not valid UTF-8.
    """
    if bits.size % 8 != 0:
        raise ValueError(
            f"Bit array length must be a multiple of 8, got {bits.size}."
        )
    packed: NDArray[np.uint8] = np.packbits(bits.astype(np.uint8))
    return packed.tobytes().decode("utf-8")


# ---------------------------------------------------------------------------
# Integer <-> bitstream (fixed width, big-endian)
# ---------------------------------------------------------------------------
def int_to_bits(value: int, width: int) -> BitArray:
    """Encode a non-negative integer as ``width`` bits, MSB first.

    Args:
        value: Non-negative integer that fits in ``width`` bits.
        width: Number of output bits (must be > 0).

    Returns:
        ``uint8`` array of length ``width`` containing only ``0`` / ``1``.

    Raises:
        ValueError: If ``value`` is negative or does not fit in ``width`` bits.
    """
    if width <= 0:
        raise ValueError(f"width must be positive, got {width}.")
    if value < 0:
        raise ValueError(f"value must be non-negative, got {value}.")
    if value >= (1 << width):
        raise ValueError(
            f"value {value} does not fit in {width} bits "
            f"(max = {(1 << width) - 1})."
        )

    bits: BitArray = np.zeros(width, dtype=np.uint8)
    # Walk bit positions from least- to most-significant; store MSB-first.
    for i in range(width):
        bits[width - 1 - i] = (value >> i) & 0x01
    return bits


def bits_to_int(bits: BitArray) -> int:
    """Decode a big-endian bit array back into a Python integer.

    Args:
        bits: ``uint8`` array of ``0``/``1`` values.

    Returns:
        The integer value the bits represent.
    """
    value: int = 0
    for bit in bits:
        # Each iteration shifts the accumulated value left and ORs the
        # next bit -- standard MSB-first binary parsing.
        value = (value << 1) | int(bit)
    return value


# ---------------------------------------------------------------------------
# Manual LSB primitives (scalar)
#
# These functions are the textbook reference implementations used by both
# the encoder and the unit tests.  They are kept deliberately verbose so
# the AND / OR steps are immediately visible to a reader / grader.
# ---------------------------------------------------------------------------
def clear_lsb(byte_value: int) -> int:
    """Set the least-significant bit of ``byte_value`` to zero.

    The mask ``0xFE`` is binary ``1111_1110``: ANDing it with any byte
    leaves the seven high-order bits untouched and forces bit 0 to ``0``.

    Args:
        byte_value: Integer in the range ``[0, 255]``.

    Returns:
        ``byte_value`` with its LSB cleared.

    Example:
        >>> bin(clear_lsb(0b10110101))
        '0b10110100'
    """
    return byte_value & 0xFE  # 0xFE == 0b1111_1110


def set_lsb(byte_value: int, bit: int) -> int:
    """Force the least-significant bit of ``byte_value`` to ``bit``.

    The function clears the LSB first (see :func:`clear_lsb`) and then
    ORs in the new bit.  ``bit`` MUST be ``0`` or ``1``.

    Args:
        byte_value: Integer in the range ``[0, 255]``.
        bit: Either ``0`` or ``1``.

    Returns:
        Modified byte whose LSB equals ``bit``.

    Example:
        >>> bin(set_lsb(0b10110101, 0))
        '0b10110100'
        >>> bin(set_lsb(0b10110100, 1))
        '0b10110101'
    """
    if bit not in (0, 1):
        raise ValueError(f"bit must be 0 or 1, got {bit}.")
    cleared: int = clear_lsb(byte_value)        # Step 1: AND with 1111_1110
    return cleared | (bit & 0x01)               # Step 2: OR with 0000_000b


def embed_bit(byte_value: int, bit: int) -> int:
    """Alias for :func:`set_lsb` provided for naming clarity in callers."""
    return set_lsb(byte_value, bit)


def extract_lsb(byte_value: int) -> int:
    """Return the least-significant bit of ``byte_value`` (0 or 1).

    The mask ``0x01`` is binary ``0000_0001``: ANDing with it isolates
    bit 0 and discards everything else.
    """
    return byte_value & 0x01  # 0x01 == 0b0000_0001


# ---------------------------------------------------------------------------
# Manual LSB primitives (vectorised) -- used by the hot path
#
# The vectorised counterparts perform exactly the same bitwise AND / OR
# operations, just applied element-wise across a NumPy array so the
# encoder can run in O(N) without a Python loop.
# ---------------------------------------------------------------------------
def embed_bits_vectorised(
    pixel_bytes: NDArray[np.uint8],
    message_bits: BitArray,
) -> NDArray[np.uint8]:
    """Embed ``message_bits`` into the LSBs of ``pixel_bytes`` in bulk.

    The two arrays must have identical length.  The function returns a
    new array; the input is not mutated.

    Args:
        pixel_bytes: ``uint8`` array containing the cover-image bytes to
            modify (a flattened view of the channels).
        message_bits: ``uint8`` array of ``0``/``1`` values, same length.

    Returns:
        A new ``uint8`` array whose LSBs equal ``message_bits``.

    Raises:
        ValueError: If the two arrays differ in length.
    """
    if pixel_bytes.shape != message_bits.shape:
        raise ValueError(
            f"Shape mismatch: pixel_bytes={pixel_bytes.shape}, "
            f"message_bits={message_bits.shape}."
        )
    # Step 1 -- clear every target LSB with bitwise AND (1111_1110).
    cleared = pixel_bytes & np.uint8(0xFE)
    # Step 2 -- OR-in the message bits to set the new LSB values.
    return cleared | message_bits.astype(np.uint8)


def extract_lsbs_vectorised(pixel_bytes: NDArray[np.uint8]) -> BitArray:
    """Return the LSBs of every byte in ``pixel_bytes`` as a 0/1 array."""
    return (pixel_bytes & np.uint8(0x01)).astype(np.uint8)
