"""Custom exception hierarchy for stego-lsb.

A small, dedicated hierarchy makes it possible for callers (CLI, GUI,
tests) to react to specific failure modes without parsing string messages.
"""

from __future__ import annotations

__all__ = [
    "StegoError",
    "CapacityError",
    "InvalidHeaderError",
    "InvalidImageError",
    "DecodingError",
]


class StegoError(Exception):
    """Base class for every error raised by this package."""


class CapacityError(StegoError):
    """Raised when a message is larger than the image can hold.

    Attributes:
        required_bits: Number of bits the payload would occupy.
        available_bits: Number of bits the cover image actually offers.
    """

    def __init__(self, required_bits: int, available_bits: int) -> None:
        self.required_bits = required_bits
        self.available_bits = available_bits
        super().__init__(
            f"Message requires {required_bits} bits but the image only "
            f"provides {available_bits} bits of LSB capacity."
        )


class InvalidHeaderError(StegoError):
    """Raised when the magic / terminator markers do not match on decode."""


class InvalidImageError(StegoError):
    """Raised for unsupported or corrupted image inputs."""


class DecodingError(StegoError):
    """Raised when extracted bits cannot be turned back into valid text."""
