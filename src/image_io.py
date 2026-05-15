"""Image input / output for stego-lsb.

Pillow is used strictly for *reading* and *writing* image files; once an
image has been loaded it lives inside the program as a NumPy ``uint8``
array of shape ``(height, width, 3)`` -- the conventional RGB layout.

Only PNG output is supported.  PNG uses lossless DEFLATE compression, so
modifying the LSB plane survives a save/load round trip exactly.  JPEG
and other lossy formats would silently destroy the hidden bits and are
explicitly rejected.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from .exceptions import InvalidImageError

__all__ = [
    "load_image",
    "save_image",
    "ensure_rgb",
]

_LOGGER = logging.getLogger(__name__)

# Pillow modes that we accept on input.  Anything else is converted to RGB
# explicitly via ``ensure_rgb``.
_ACCEPTED_MODES: frozenset[str] = frozenset({"RGB", "RGBA", "L", "P"})


def load_image(path: str | os.PathLike[str]) -> NDArray[np.uint8]:
    """Load an image file into a ``(H, W, 3)`` ``uint8`` NumPy array.

    The file is read with Pillow, then converted to plain RGB so the rest
    of the pipeline can assume three 8-bit channels.

    Args:
        path: Filesystem path to the source image.

    Returns:
        ``uint8`` array with shape ``(height, width, 3)`` -- the raw data
        matrix used by the encoder / decoder.

    Raises:
        InvalidImageError: If the file does not exist, cannot be opened
            by Pillow, or has an unsupported mode.
    """
    file_path = Path(path)
    if not file_path.is_file():
        raise InvalidImageError(f"Image file does not exist: {file_path}")

    try:
        with Image.open(file_path) as pil_image:
            pil_image.load()  # force decode while the file is still open
            mode: str = pil_image.mode
            _LOGGER.debug("Loaded %s (mode=%s, size=%s)",
                          file_path, mode, pil_image.size)

            if mode not in _ACCEPTED_MODES:
                raise InvalidImageError(
                    f"Unsupported image mode '{mode}' for {file_path}. "
                    f"Accepted: {sorted(_ACCEPTED_MODES)}."
                )

            rgb_image = pil_image.convert("RGB")
    except (OSError, ValueError) as exc:
        raise InvalidImageError(
            f"Could not open image '{file_path}': {exc}"
        ) from exc

    array: NDArray[np.uint8] = np.asarray(rgb_image, dtype=np.uint8)
    if array.ndim != 3 or array.shape[2] != 3:
        raise InvalidImageError(
            f"Expected a 3-channel RGB array, got shape {array.shape}."
        )
    return array


def save_image(array: NDArray[np.uint8], path: str | os.PathLike[str]) -> None:
    """Persist a ``(H, W, 3)`` ``uint8`` array as a lossless PNG.

    A non-PNG extension is treated as a programming error rather than a
    silent footgun: writing the array as JPEG would corrupt the LSBs and
    therefore lose the hidden message.

    Args:
        array: RGB pixel matrix with dtype ``uint8`` and shape ``(H, W, 3)``.
        path: Destination file path.  Must end in ``.png`` (case-insensitive).

    Raises:
        InvalidImageError: If validation of the array or the path fails.
    """
    file_path = Path(path)
    if file_path.suffix.lower() != ".png":
        raise InvalidImageError(
            f"Output must be a .png file (got '{file_path.suffix}'). "
            "PNG is mandatory because LSB steganography requires lossless "
            "compression."
        )

    if array.dtype != np.uint8:
        raise InvalidImageError(
            f"Pixel array must be uint8, got {array.dtype}."
        )
    if array.ndim != 3 or array.shape[2] != 3:
        raise InvalidImageError(
            f"Pixel array must have shape (H, W, 3), got {array.shape}."
        )

    file_path.parent.mkdir(parents=True, exist_ok=True)
    pil_image = Image.fromarray(array, mode="RGB")
    pil_image.save(file_path, format="PNG", compress_level=6)
    _LOGGER.debug("Saved stego image to %s", file_path)


def ensure_rgb(array: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """Return a contiguous ``uint8`` RGB view of ``array``.

    Useful when callers obtain pixel data through other means -- for
    instance, copying from a ``cv2.cvtColor`` result or a memory-mapped
    region.  The function asserts dtype, shape and contiguity so the rest
    of the pipeline can rely on those invariants.
    """
    if array.dtype != np.uint8:
        raise InvalidImageError(
            f"Expected uint8 pixel data, got {array.dtype}."
        )
    if array.ndim != 3 or array.shape[2] != 3:
        raise InvalidImageError(
            f"Expected (H, W, 3) RGB array, got {array.shape}."
        )
    if not array.flags["C_CONTIGUOUS"]:
        return np.ascontiguousarray(array)
    return array
