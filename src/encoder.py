"""Embed text into the LSB plane of an RGB image.

High-level pipeline::

    text  --UTF-8-->  bytes  --unpack-->  bits
                                            |
                                            v
              [ MAGIC | LENGTH | MESSAGE | TERMINATOR ]   (header + payload)
                                            |
                                            v
            R/G/B channels --AND 0xFE--> --OR bit--> stego pixels
                                            |
                                            v
                                      lossless PNG

Every step uses only NumPy primitives and the manual AND / OR helpers
from :mod:`src.bit_utils`.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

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
    embed_bits_vectorised,
    int_to_bits,
    text_to_bits,
)
from .exceptions import CapacityError, InvalidImageError

if TYPE_CHECKING:  # pragma: no cover -- imports only used for type hints.
    pass

__all__ = [
    "encode",
    "compute_capacity_bits",
    "build_payload",
]

_LOGGER = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Capacity helpers
# ---------------------------------------------------------------------------
def compute_capacity_bits(image: NDArray[np.uint8]) -> int:
    """Return the maximum number of bits the image can store in its LSBs.

    With one bit per byte and three bytes per pixel, capacity equals
    ``height * width * 3`` bits.  The header overhead is *not* subtracted
    here -- callers that want the usable message capacity should subtract
    :data:`src.HEADER_OVERHEAD_BITS` themselves.
    """
    if image.ndim != 3 or image.shape[2] != 3:
        raise InvalidImageError(
            f"Expected (H, W, 3) RGB array, got {image.shape}."
        )
    height, width, channels = image.shape
    return int(height * width * channels)


# ---------------------------------------------------------------------------
# Payload assembly
# ---------------------------------------------------------------------------
def build_payload(message: str) -> BitArray:
    """Construct the full bitstream that will be written into the image.

    Layout (MSB first throughout)::

        [ MAGIC (16) | LENGTH (32) | MESSAGE (N) | TERMINATOR (16) ]

    Args:
        message: UTF-8 string to hide.  May be empty.

    Returns:
        ``uint8`` array of bits ready for embedding.
    """
    message_bits: BitArray = text_to_bits(message)
    message_length: int = int(message_bits.size)

    magic_bits: BitArray = int_to_bits(MAGIC, MAGIC_BITS)
    length_bits: BitArray = int_to_bits(message_length, LENGTH_BITS)
    terminator_bits: BitArray = int_to_bits(TERMINATOR, TERMINATOR_BITS)

    # ``concatenate`` produces a single contiguous array, the form expected
    # by the vectorised LSB writer.
    payload: BitArray = np.concatenate(
        [magic_bits, length_bits, message_bits, terminator_bits]
    ).astype(np.uint8)

    _LOGGER.debug(
        "Built payload: magic=%d bits, length-field=%d bits, "
        "message=%d bits, terminator=%d bits, total=%d bits.",
        MAGIC_BITS, LENGTH_BITS, message_length, TERMINATOR_BITS, payload.size,
    )
    return payload


# ---------------------------------------------------------------------------
# Public encoder
# ---------------------------------------------------------------------------
def encode(image: NDArray[np.uint8], message: str) -> NDArray[np.uint8]:
    """Return a copy of ``image`` with ``message`` hidden in its LSB plane.

    The algorithm is sequential: payload bits are written into the cover
    image left-to-right, top-to-bottom, then channel-by-channel
    (R, G, B for pixel 0, then R, G, B for pixel 1, ...).  This ordering
    matches the natural row-major flatten of a NumPy ``(H, W, 3)`` array,
    which keeps the implementation short and the decoder symmetrical.

    Args:
        image: Cover image as a ``(H, W, 3)`` ``uint8`` array.
        message: UTF-8 text to embed.  May be empty.

    Returns:
        New ``(H, W, 3)`` ``uint8`` array -- the stego image.  The cover
        image itself is **not** modified.

    Raises:
        InvalidImageError: If the cover image has the wrong shape / dtype.
        CapacityError: If the payload does not fit in the available LSBs.
    """
    if image.dtype != np.uint8:
        raise InvalidImageError(f"Cover image must be uint8, got {image.dtype}.")
    if image.ndim != 3 or image.shape[2] != 3:
        raise InvalidImageError(
            f"Cover image must have shape (H, W, 3), got {image.shape}."
        )

    capacity_bits: int = compute_capacity_bits(image)
    payload: BitArray = build_payload(message)

    if payload.size > capacity_bits:
        message_bits = payload.size - HEADER_OVERHEAD_BITS
        usable_bits = capacity_bits - HEADER_OVERHEAD_BITS
        _LOGGER.error(
            "Message too large: %d message bits requested, only %d available.",
            message_bits, usable_bits,
        )
        raise CapacityError(
            required_bits=int(payload.size),
            available_bits=int(capacity_bits),
        )

    # Work on a flat view so the AND/OR operations apply to a 1-D slice.
    # ``copy=True`` guarantees we never mutate the caller's array.
    stego_flat: NDArray[np.uint8] = image.flatten().copy()

    n: int = int(payload.size)
    # ----- Manual LSB write (vectorised AND/OR) -----
    # Step 1: clear the LSBs of the first n bytes  ->  byte & 0b1111_1110
    # Step 2: OR-in the payload bits               ->  cleared | payload
    stego_flat[:n] = embed_bits_vectorised(stego_flat[:n], payload)

    # Reshape back to the original (H, W, 3) layout for saving.
    stego_image: NDArray[np.uint8] = stego_flat.reshape(image.shape)
    _LOGGER.info(
        "Embedded %d payload bits into image of capacity %d bits "
        "(%.2f%% used).",
        payload.size, capacity_bits, 100.0 * payload.size / capacity_bits,
    )
    return stego_image
