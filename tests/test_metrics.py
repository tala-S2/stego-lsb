"""Unit tests for :mod:`src.metrics`."""

from __future__ import annotations

import math

import numpy as np
import pytest

from src.encoder import encode
from src.exceptions import InvalidImageError
from src.metrics import (
    build_report,
    capacity_bits,
    capacity_used_ratio,
    mse,
    psnr,
    sha256_hex,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def sample_cover() -> np.ndarray:
    rng = np.random.default_rng(7)
    return rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)


# ---------------------------------------------------------------------------
# Core metrics
# ---------------------------------------------------------------------------
class TestMSEandPSNR:
    def test_identical_images(self, sample_cover: np.ndarray) -> None:
        assert mse(sample_cover, sample_cover) == 0.0
        assert psnr(sample_cover, sample_cover) == math.inf

    def test_mse_known_value(self) -> None:
        a = np.zeros((2, 2, 3), dtype=np.uint8)
        b = np.zeros((2, 2, 3), dtype=np.uint8)
        b[0, 0, 0] = 10
        # Sum of squared differences = 100; total entries = 12.
        assert mse(a, b) == pytest.approx(100.0 / 12.0)

    def test_psnr_high_for_lsb_change(self, sample_cover: np.ndarray) -> None:
        stego = encode(sample_cover, "secret")
        # PSNR for a pure LSB-only modification should always be very high.
        score = psnr(sample_cover, stego)
        assert math.isfinite(score)
        assert score > 50.0

    def test_shape_mismatch(self) -> None:
        with pytest.raises(InvalidImageError):
            mse(
                np.zeros((4, 4, 3), dtype=np.uint8),
                np.zeros((5, 5, 3), dtype=np.uint8),
            )


# ---------------------------------------------------------------------------
# Capacity helpers
# ---------------------------------------------------------------------------
class TestCapacity:
    def test_capacity_bits(self, sample_cover: np.ndarray) -> None:
        assert capacity_bits(sample_cover) == 32 * 32 * 3

    def test_capacity_used_ratio_increases(self, sample_cover: np.ndarray) -> None:
        small = capacity_used_ratio("hi", sample_cover)
        big = capacity_used_ratio("hi" * 100, sample_cover)
        assert 0 < small < big < 1


# ---------------------------------------------------------------------------
# SHA-256
# ---------------------------------------------------------------------------
class TestSha:
    def test_known_digest(self) -> None:
        # Standard test vector for SHA-256("abc").
        assert sha256_hex("abc") == (
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        )

    def test_string_and_bytes_match(self) -> None:
        assert sha256_hex("hello") == sha256_hex(b"hello")


# ---------------------------------------------------------------------------
# Aggregated report
# ---------------------------------------------------------------------------
class TestReport:
    def test_report_round_trip(self, sample_cover: np.ndarray) -> None:
        message = "integrity test"
        stego = encode(sample_cover, message)
        report = build_report(
            sample_cover, stego,
            decoded_message=message,
            original_message=message,
        )
        assert report.sha256_match is True
        assert report.bits_changed > 0
        assert math.isfinite(report.psnr_db)
        text = report.to_text()
        assert "PASS" in text
        assert "PSNR" in text

    def test_report_detects_mismatch(self, sample_cover: np.ndarray) -> None:
        stego = encode(sample_cover, "alpha")
        report = build_report(
            sample_cover, stego,
            decoded_message="beta",
            original_message="alpha",
        )
        assert report.sha256_match is False
        assert "FAIL" in report.to_text()
