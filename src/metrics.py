"""Quality metrics for the stego-lsb pipeline.

The metrics here are intentionally minimal but objective:

* **MSE** -- Mean Squared Error between cover and stego pixels.
* **PSNR** -- Peak Signal-to-Noise Ratio (dB).  Higher is better; values
  above 50 dB indicate visually indistinguishable images.
* **Capacity** -- both the absolute LSB capacity in bits and the
  proportion used by a particular payload.
* **SHA-256** -- exact equality check that proves end-to-end data
  integrity (the brief calls this "data integrity").
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

from . import HEADER_OVERHEAD_BITS
from .exceptions import InvalidImageError

__all__ = [
    "mse",
    "psnr",
    "sha256_hex",
    "capacity_bits",
    "capacity_used_ratio",
    "AnalysisReport",
]


# ---------------------------------------------------------------------------
# Pure metric functions
# ---------------------------------------------------------------------------
_MAX_PIXEL_VALUE: Final[float] = 255.0


def mse(cover: NDArray[np.uint8], stego: NDArray[np.uint8]) -> float:
    """Return the Mean Squared Error between two equally-shaped images.

    Args:
        cover: Reference image, ``uint8`` array.
        stego: Modified image, same shape & dtype.

    Returns:
        Non-negative float; ``0.0`` indicates perfect equality.

    Raises:
        InvalidImageError: If the shapes differ.
    """
    if cover.shape != stego.shape:
        raise InvalidImageError(
            f"Shape mismatch: cover={cover.shape}, stego={stego.shape}."
        )
    # Promote to int32 before the subtraction to avoid uint8 wrap-around.
    diff = cover.astype(np.int32) - stego.astype(np.int32)
    return float(np.mean(diff * diff))


def psnr(cover: NDArray[np.uint8], stego: NDArray[np.uint8]) -> float:
    """Return the Peak Signal-to-Noise Ratio in decibels.

    Identical images return ``math.inf`` rather than raising; this matches
    the convention used by image-quality libraries such as scikit-image.
    """
    error = mse(cover, stego)
    if error == 0.0:
        return math.inf
    return 10.0 * math.log10((_MAX_PIXEL_VALUE * _MAX_PIXEL_VALUE) / error)


def sha256_hex(data: str | bytes) -> str:
    """Return the lowercase hex SHA-256 digest of ``data``.

    Strings are encoded as UTF-8 before hashing so the result is stable
    across operating systems.
    """
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# Capacity helpers
# ---------------------------------------------------------------------------
def capacity_bits(image: NDArray[np.uint8]) -> int:
    """Return the total LSB capacity (in bits) of ``image``."""
    if image.ndim != 3 or image.shape[2] != 3:
        raise InvalidImageError(
            f"Expected (H, W, 3) RGB array, got {image.shape}."
        )
    height, width, channels = image.shape
    return int(height * width * channels)


def capacity_used_ratio(message: str, image: NDArray[np.uint8]) -> float:
    """Return the fraction of LSB capacity consumed by ``message`` (0..1)."""
    total_bits = capacity_bits(image)
    used_bits = HEADER_OVERHEAD_BITS + 8 * len(message.encode("utf-8"))
    return used_bits / total_bits if total_bits > 0 else 0.0


# ---------------------------------------------------------------------------
# Aggregated report
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AnalysisReport:
    """Container for the metrics produced by the ``analyze`` CLI command."""

    cover_shape: tuple[int, int, int]
    stego_shape: tuple[int, int, int]
    mse: float
    psnr_db: float
    capacity_bits_total: int
    bits_changed: int
    cover_sha256: str
    stego_sha256: str
    decoded_message_sha256: str | None = None
    sha256_match: bool | None = None

    def to_text(self) -> str:
        """Format the report as a human-readable, fixed-width block."""
        lines: list[str] = [
            "=" * 60,
            "  stego-lsb :: analysis report",
            "=" * 60,
            f"  Cover shape         : {self.cover_shape}",
            f"  Stego shape         : {self.stego_shape}",
            f"  MSE                 : {self.mse:.6f}",
            f"  PSNR                : {self.psnr_db:.2f} dB"
            if math.isfinite(self.psnr_db)
            else "  PSNR                : +inf dB (images identical)",
            f"  Capacity (bits)     : {self.capacity_bits_total:,}",
            f"  LSBs flipped        : {self.bits_changed:,} "
            f"({100.0 * self.bits_changed / self.capacity_bits_total:.4f}%)",
            f"  Cover  SHA-256      : {self.cover_sha256}",
            f"  Stego  SHA-256      : {self.stego_sha256}",
        ]
        if self.decoded_message_sha256 is not None:
            lines.append(f"  Decoded msg SHA-256 : {self.decoded_message_sha256}")
            lines.append(
                "  Integrity check     : "
                + ("PASS" if self.sha256_match else "FAIL")
            )
        lines.append("=" * 60)
        return "\n".join(lines)


def build_report(
    cover: NDArray[np.uint8],
    stego: NDArray[np.uint8],
    *,
    decoded_message: str | None = None,
    original_message: str | None = None,
) -> AnalysisReport:
    """Assemble an :class:`AnalysisReport` from raw inputs.

    The optional ``decoded_message`` / ``original_message`` arguments
    enable the SHA-256 round-trip check used by the ``analyze`` CLI.
    """
    if cover.shape != stego.shape:
        raise InvalidImageError(
            f"Shape mismatch: cover={cover.shape}, stego={stego.shape}."
        )

    # XOR LSBs of cover & stego to count exactly how many bits were flipped.
    cover_lsb = cover.flatten() & np.uint8(0x01)
    stego_lsb = stego.flatten() & np.uint8(0x01)
    bits_changed = int(np.count_nonzero(cover_lsb ^ stego_lsb))

    decoded_sha: str | None = None
    sha_match: bool | None = None
    if decoded_message is not None and original_message is not None:
        decoded_sha = sha256_hex(decoded_message)
        sha_match = decoded_sha == sha256_hex(original_message)

    return AnalysisReport(
        cover_shape=tuple(int(x) for x in cover.shape),  # type: ignore[arg-type]
        stego_shape=tuple(int(x) for x in stego.shape),  # type: ignore[arg-type]
        mse=mse(cover, stego),
        psnr_db=psnr(cover, stego),
        capacity_bits_total=capacity_bits(cover),
        bits_changed=bits_changed,
        cover_sha256=sha256_hex(cover.tobytes()),
        stego_sha256=sha256_hex(stego.tobytes()),
        decoded_message_sha256=decoded_sha,
        sha256_match=sha_match,
    )
