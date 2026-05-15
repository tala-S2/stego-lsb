"""Recover text from a stego image produced by :mod:`src.encoder`.

The decoder mirrors the encoder exactly:

1. Flatten the image to a 1-D byte stream in row-major order.
2. Extract the LSB of every byte with a bitwise AND ``& 0x01``.
3. Validate the magic signature -- abort early on a non-stego image.
4. Read the 32-bit message-length field.
5. Slice out exactly that many message bits.
6. Validate the trailing terminator marker.
7. Pack the message bits back into bytes and decode as UTF-8.

Both the magic and the terminator must be valid for a decode to succeed:
this dual check is the source of the project brief's "maximum reliability
and automatic decoding" requirement.
"""

from __future__ import annotations

import logging

import numpy as np
from numpy.typing import NDArray

from . import (
    HEADER_OVERHEAD_BITS,
    LENGTH_BITS,
    MAGIC,
    MAGIC_BITS,
    TERMINATOR,
    TERMINATOR_BITS,
)
from .bit_utils import (
    BitArray,
    bits_to_int,
    bits_to_text,
    extract_lsbs_vectorised,
)
from .exceptions import DecodingError, InvalidHeaderError, InvalidImageError

__all__ = ["decode"]

_LOGGER = logging.getLogger(__name__)


def decode(image: NDArray[np.uint8]) -> str:
    """Return the UTF-8 text hidden in the LSB plane of ``image``.

    Args:
        image: Stego image as a ``(H, W, 3)`` ``uint8`` array.

    Returns:
        The recovered string -- exactly equal to the original message
        passed to :func:`src.encoder.encode`.

    Raises:
        InvalidImageError: If the input array does not have the expected
            shape / dtype.
        InvalidHeaderError: If the magic or terminator markers do not
            match, or if the recorded message length is impossible.
        DecodingError: If the recovered bytes are not valid UTF-8.
    """
    if image.dtype != np.uint8:
        raise InvalidImageError(f"Image must be uint8, got {image.dtype}.")
    if image.ndim != 3 or image.shape[2] != 3:
        raise InvalidImageError(
            f"Image must have shape (H, W, 3), got {image.shape}."
        )

    # Flatten to match the encoder's traversal order.
    flat_bytes: NDArray[np.uint8] = image.flatten()

    # Extract the entire LSB plane up-front; slicing is essentially free.
    lsb_plane: BitArray = extract_lsbs_vectorised(flat_bytes)
    total_bits: int = int(lsb_plane.size)

    if total_bits < HEADER_OVERHEAD_BITS:
        raise InvalidHeaderError(
            "Image is too small to contain even the fixed header "
            f"({HEADER_OVERHEAD_BITS} bits required, got {total_bits})."
        )

    # ----- 1. Magic signature ------------------------------------------------
    cursor: int = 0
    magic_bits = lsb_plane[cursor:cursor + MAGIC_BITS]
    cursor += MAGIC_BITS

    magic_value: int = bits_to_int(magic_bits)
    if magic_value != MAGIC:
        raise InvalidHeaderError(
            f"Magic signature mismatch: expected 0x{MAGIC:04X}, "
            f"found 0x{magic_value:04X}.  This image was not produced by "
            "stego-lsb (or has been corrupted)."
        )

    # ----- 2. Message length -------------------------------------------------
    length_bits = lsb_plane[cursor:cursor + LENGTH_BITS]
    cursor += LENGTH_BITS
    message_length: int = bits_to_int(length_bits)

    expected_total: int = (
        MAGIC_BITS + LENGTH_BITS + message_length + TERMINATOR_BITS
    )
    if expected_total > total_bits:
        raise InvalidHeaderError(
            f"Recorded message length ({message_length} bits) exceeds the "
            f"image capacity ({total_bits} bits).  The header is corrupted."
        )
    if message_length % 8 != 0:
        raise InvalidHeaderError(
            f"Message length must be a multiple of 8 bits, got "
            f"{message_length}."
        )

    # ----- 3. Message body ---------------------------------------------------
    message_bits: BitArray = lsb_plane[cursor:cursor + message_length]
    cursor += message_length

    # ----- 4. Terminator -----------------------------------------------------
    terminator_bits = lsb_plane[cursor:cursor + TERMINATOR_BITS]
    cursor += TERMINATOR_BITS
    terminator_value: int = bits_to_int(terminator_bits)
    if terminator_value != TERMINATOR:
        raise InvalidHeaderError(
            f"Terminator mismatch: expected 0x{TERMINATOR:04X}, "
            f"found 0x{terminator_value:04X}.  Payload is corrupted."
        )

    # ----- 5. Decode bytes ---------------------------------------------------
    try:
        message: str = bits_to_text(message_bits)
    except UnicodeDecodeError as exc:
        raise DecodingError(
            "Recovered bits do not form valid UTF-8 text."
        ) from exc

    _LOGGER.info(
        "Decoded %d-bit message (%d UTF-8 bytes) successfully.",
        message_length, message_length // 8,
    )
    return message
