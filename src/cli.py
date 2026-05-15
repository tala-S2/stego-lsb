"""Command-line interface for stego-lsb.

Usage::

    python -m src.cli encode  --input cover.png --message "secret" --output stego.png
    python -m src.cli encode  --input cover.png --message-file note.txt --output stego.png
    python -m src.cli decode  --input stego.png
    python -m src.cli decode  --input stego.png --output recovered.txt
    python -m src.cli analyze --cover cover.png --stego stego.png

The ``analyze`` subcommand prints PSNR, MSE, capacity utilisation and a
SHA-256 integrity check (when both images contain a recoverable payload).
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .decoder import decode
from .encoder import encode
from .exceptions import StegoError
from .image_io import load_image, save_image
from .metrics import build_report

__all__ = ["main", "build_parser"]

_LOGGER = logging.getLogger("stego_lsb.cli")


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    """Construct and return the argparse parser used by :func:`main`."""
    parser = argparse.ArgumentParser(
        prog="stego-lsb",
        description=(
            "LSB image steganography toolkit: hide UTF-8 text inside the "
            "least-significant bits of a PNG image and recover it byte-"
            "for-byte."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable DEBUG-level logging.",
    )

    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    # ----- encode ------------------------------------------------------------
    enc = sub.add_parser(
        "encode",
        help="Embed a message into a cover image.",
        description="Embed a UTF-8 message into the LSB plane of an image.",
    )
    enc.add_argument("--input", required=True, type=Path,
                     help="Path to the cover image (any format Pillow supports).")
    enc.add_argument("--output", required=True, type=Path,
                     help="Path of the stego PNG to write.")
    msg_group = enc.add_mutually_exclusive_group(required=True)
    msg_group.add_argument("--message", type=str,
                           help="Inline UTF-8 message string.")
    msg_group.add_argument("--message-file", type=Path,
                           help="Read the message from a UTF-8 text file.")

    # ----- decode ------------------------------------------------------------
    dec = sub.add_parser(
        "decode",
        help="Extract a message from a stego image.",
        description="Recover the UTF-8 text hidden in a stego PNG.",
    )
    dec.add_argument("--input", required=True, type=Path,
                     help="Path to the stego image.")
    dec.add_argument("--output", type=Path, default=None,
                     help="Optional path to write the recovered text to. "
                          "If omitted, the message is printed to stdout.")

    # ----- analyze -----------------------------------------------------------
    ana = sub.add_parser(
        "analyze",
        help="Compute PSNR / MSE / capacity / SHA-256 integrity.",
        description="Compare a cover/stego pair and report quality metrics.",
    )
    ana.add_argument("--cover", required=True, type=Path,
                     help="Original (cover) image.")
    ana.add_argument("--stego", required=True, type=Path,
                     help="Stego image produced by 'encode'.")
    ana.add_argument("--message", type=str, default=None,
                     help="Optional original message; enables a SHA-256 "
                          "integrity comparison after auto-decoding.")
    ana.add_argument("--message-file", type=Path, default=None,
                     help="Optional path to the original message file.")

    return parser


# ---------------------------------------------------------------------------
# Subcommand handlers
# ---------------------------------------------------------------------------
def _read_message(args: argparse.Namespace) -> str:
    """Resolve ``--message`` / ``--message-file`` into a single string."""
    if args.message is not None:
        return args.message
    if args.message_file is not None:
        path: Path = args.message_file
        if not path.is_file():
            raise SystemExit(f"Message file not found: {path}")
        return path.read_text(encoding="utf-8")
    raise SystemExit("No message provided.")


def _cmd_encode(args: argparse.Namespace) -> int:
    cover = load_image(args.input)
    message = _read_message(args)
    stego = encode(cover, message)
    save_image(stego, args.output)
    _LOGGER.info("Wrote stego image to %s", args.output)
    print(f"OK: hid {len(message.encode('utf-8'))} bytes inside {args.output}")
    return 0


def _cmd_decode(args: argparse.Namespace) -> int:
    stego = load_image(args.input)
    message = decode(stego)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(message, encoding="utf-8")
        print(f"OK: wrote {len(message.encode('utf-8'))} bytes to {args.output}")
    else:
        # Plain print -- callers can pipe / redirect freely.
        sys.stdout.write(message)
        sys.stdout.write("\n")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    cover = load_image(args.cover)
    stego = load_image(args.stego)

    # If the user supplied the original message, we attempt an automatic
    # round-trip decode and SHA-256 comparison.
    original: str | None = None
    if args.message is not None:
        original = args.message
    elif args.message_file is not None:
        original = args.message_file.read_text(encoding="utf-8")

    decoded: str | None = None
    try:
        decoded = decode(stego)
    except StegoError as exc:
        _LOGGER.warning("Could not auto-decode stego image: %s", exc)

    report = build_report(
        cover, stego,
        decoded_message=decoded,
        original_message=original,
    )
    print(report.to_text())
    if report.sha256_match is False:
        return 2
    return 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    """Program entry point.  Returns a POSIX-style exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    handlers = {
        "encode": _cmd_encode,
        "decode": _cmd_decode,
        "analyze": _cmd_analyze,
    }
    try:
        return handlers[args.command](args)
    except StegoError as exc:
        _LOGGER.error("%s: %s", type(exc).__name__, exc)
        return 1


if __name__ == "__main__":  # pragma: no cover -- manual invocation only.
    raise SystemExit(main())
