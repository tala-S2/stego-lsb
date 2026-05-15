"""stego-lsb: a transparent, educational LSB image-steganography toolkit.

This package hides UTF-8 text inside the least-significant bits of the
red, green and blue channels of a PNG image, and recovers it byte-for-byte.

The implementation deliberately avoids any specialised steganography
library: only NumPy (matrix processing) and Pillow (lossless I/O) are used.
Every bit-level operation is implemented manually with bitwise AND / OR
so the algorithm is auditable end-to-end.

Public modules:
    bit_utils  -- text <-> bitstream and manual LSB primitives.
    image_io   -- read / write PNG images as NumPy arrays.
    encoder    -- embed a message into a cover image.
    decoder    -- extract a message from a stego image.
    metrics    -- objective quality metrics (MSE / PSNR / SHA-256).
    cli        -- argparse-driven command-line interface.

Author:
    stego-lsb contributors.

License:
    MIT (see LICENSE).
"""

from __future__ import annotations

__all__ = [
    "__version__",
    "MAGIC",
    "TERMINATOR",
    "MAGIC_BITS",
    "LENGTH_BITS",
    "TERMINATOR_BITS",
    "HEADER_OVERHEAD_BITS",
]

# ---------------------------------------------------------------------------
# Package version
# ---------------------------------------------------------------------------
__version__: str = "1.0.0"

# ---------------------------------------------------------------------------
# Header constants -- referenced by encoder, decoder and tests.
#
# Layout of the embedded payload (most-significant bit first):
#
#     +-------------------+----------------------+----------------+----------------------+
#     |  16-bit magic     |  32-bit length (in   |  N message     |  16-bit terminator   |
#     |  signature 'ST'   |  bits, big-endian)   |  bits          |  marker  0xCAFE      |
#     |  = 0x5354         |                      |                |                      |
#     +-------------------+----------------------+----------------+----------------------+
#
# The magic value 0x5354 is the ASCII pair 'S','T' -- the leading two bytes
# of the conceptual 'STEG' marker described in the project brief.  Sixteen
# bits is sufficient to detect a non-stego image with a false-positive rate
# of roughly 1 / 65 536, while keeping the per-image overhead small.
# ---------------------------------------------------------------------------
MAGIC: int = 0x5354          # 'ST' -- STEG marker (16 bits).
TERMINATOR: int = 0xCAFE     # End-of-payload sentinel (16 bits).

MAGIC_BITS: int = 16
LENGTH_BITS: int = 32
TERMINATOR_BITS: int = 16

# Total fixed overhead added to every payload, in bits.
HEADER_OVERHEAD_BITS: int = MAGIC_BITS + LENGTH_BITS + TERMINATOR_BITS  # = 64
