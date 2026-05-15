# stego-lsb

> **Hide UTF-8 text inside the least-significant bits of an RGB image — and recover it byte-for-byte.**

[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-56%20passing-brightgreen.svg)](tests/)
[![Code style](https://img.shields.io/badge/code%20style-PEP8-informational.svg)](https://peps.python.org/pep-0008/)

`stego-lsb` is a transparent, educational implementation of **Least-Significant-Bit (LSB)** image steganography. It hides a secret message inside an ordinary PNG image by flipping at most one bit per colour channel — a perturbation invisible to the human eye but perfectly recoverable. Every bit-level operation is performed manually with bitwise **AND** and **OR**, using only NumPy for the data matrix and Pillow strictly for image input/output. No specialised steganography library is used.

---

## Features

- 🔍 **Manual bit-level implementation** — explicit `byte & 0xFE` to clear the LSB and `cleared | bit` to inject the payload.
- 🧮 **NumPy-vectorised** hot path — embeds millions of bits in milliseconds without sacrificing clarity.
- 🧠 **Robust header** — 16-bit magic signature **and** 16-bit terminator marker, plus a 32-bit length field for automatic decoding.
- 🌐 **Full Unicode support** — UTF-8 encoded payloads carry any Unicode text (emoji, Arabic, CJK, mathematical symbols).
- 🛠 **Production-grade CLI** — `encode`, `decode`, `analyze` subcommands with structured logging.
- 📊 **Quantitative metrics** — PSNR, MSE, capacity utilisation and SHA-256 round-trip integrity check.
- ✅ **Tested** — 56 unit + integration tests covering bit utilities, encoder/decoder round-trip, capacity overflow, header corruption and metric correctness.
- 📦 **Lossless I/O only** — output is always PNG; JPEG and other lossy formats are explicitly rejected.

---

## How LSB steganography works

Each pixel of an RGB image is stored as three 8-bit values (one per colour channel). The **least-significant bit** of each channel contributes at most ±1 to a value already in 0–255, so flipping it changes the colour by less than 0.4 % — invisible to the eye, yet 3 bits of secret payload per pixel.

```
cover-pixel R  =  1 0 1 1 0 1 0 1     (181)
                  ─────────── ▲
                              │
                              └── least-significant bit

inject bit  =  0

step 1 (AND with 0xFE)  =  1 0 1 1 0 1 0 0     (180)   ← LSB cleared
step 2 (OR  with 0)     =  1 0 1 1 0 1 0 0     (180)   ← LSB set to 0
                                       ▲
                                       └── carries the secret bit
```

A 1024 × 1024 PNG therefore offers 3 145 728 bits of capacity — enough for ~390 KB of plain English text.

---

## Installation

```bash
git clone https://github.com/your-org/stego-lsb.git
cd stego-lsb
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Requires Python 3.10 or newer.

---

## Usage

### Encode

Hide a message inside `cover.png` and write the result to `stego.png`:

```bash
python -m src.cli encode --input cover.png \
                         --message "Meet me at midnight." \
                         --output stego.png
```

Read the message from a file instead:

```bash
python -m src.cli encode --input cover.png \
                         --message-file note.txt \
                         --output stego.png
```

### Decode

```bash
python -m src.cli decode --input stego.png
# or save the recovered text to disk:
python -m src.cli decode --input stego.png --output recovered.txt
```

### Analyze

Compute MSE, PSNR, capacity utilisation and a SHA-256 integrity check:

```bash
python -m src.cli analyze --cover cover.png \
                          --stego stego.png \
                          --message "Meet me at midnight."
```

Sample output:

```
============================================================
  stego-lsb :: analysis report
============================================================
  Cover shape         : (128, 128, 3)
  Stego shape         : (128, 128, 3)
  MSE                 : 0.004456
  PSNR                : 71.64 dB
  Capacity (bits)     : 49,152
  LSBs flipped        : 219 (0.4456%)
  Cover  SHA-256      : e16e4570…
  Stego  SHA-256      : 74961c79…
  Decoded msg SHA-256 : 1abeb94e…
  Integrity check     : PASS
============================================================
```

### As a Python library

```python
from src.encoder import encode
from src.decoder import decode
from src.image_io import load_image, save_image

cover = load_image("cover.png")
stego = encode(cover, "Hello, secret world!")
save_image(stego, "stego.png")

assert decode(load_image("stego.png")) == "Hello, secret world!"
```

---

## Project structure

```
stego-lsb/
├── README.md
├── requirements.txt
├── .gitignore
├── LICENSE
├── src/
│   ├── __init__.py            # package metadata + header constants
│   ├── exceptions.py          # custom exception hierarchy
│   ├── bit_utils.py           # text↔bits, manual AND / OR LSB ops
│   ├── image_io.py            # NumPy ↔ PNG via Pillow
│   ├── encoder.py             # cover image + text → stego image
│   ├── decoder.py             # stego image → text
│   ├── metrics.py             # MSE, PSNR, SHA-256, capacity report
│   └── cli.py                 # argparse CLI (encode / decode / analyze)
├── tests/
│   ├── __init__.py
│   ├── test_bit_utils.py
│   ├── test_encoder_decoder.py
│   └── test_metrics.py
├── examples/
│   └── usage_examples.md
└── docs/
    ├── REPORT.md              # full project report (markdown → PDF)
    └── PRESENTATION.md        # slide-by-slide design specification
```

---

## Algorithm at a glance

1. **Encode the message** as UTF-8 bytes, then expand each byte to 8 bits (MSB-first).
2. **Wrap the bits** in a header:
   `[ MAGIC (16 bits) | LENGTH (32 bits) | MESSAGE (N bits) | TERMINATOR (16 bits) ]`
3. **Flatten** the cover image to a 1-D byte stream in row-major order (`R₀, G₀, B₀, R₁, G₁, B₁, …`).
4. **Clear the LSB** of the first `N + 64` bytes with bitwise **AND** against `0b1111_1110`.
5. **Inject the payload bits** with bitwise **OR**.
6. **Reshape and save** as PNG (lossless DEFLATE — required for LSB to survive a round trip).

Decoding reverses the process: extract LSBs (`AND 0x01`), validate the magic, read the length, slice out the message, validate the terminator, decode UTF-8.

---

## Performance metrics

Empirical PSNR / MSE measurements on uniformly-random RGB cover images:

| Cover        | Capacity      | Message    | MSE        | PSNR      | Capacity used |
|--------------|--------------:|------------|-----------:|----------:|--------------:|
| 128 × 128    | 49 152 bits   | 12 chars   | 0.001 628  | 76.02 dB  | 0.33 %        |
| 128 × 128    | 49 152 bits   | 100 chars  | 0.008 870  | 68.65 dB  | 1.76 %        |
| 256 × 256    | 196 608 bits  | 1 KB       | 0.021 077  | 64.89 dB  | 4.20 %        |
| 512 × 512    | 786 432 bits  | 10 KB      | 0.052 073  | 60.96 dB  | 10.43 %       |
| 1024 × 1024  | 3 145 728 bits| 100 KB     | 0.130 298  | 56.98 dB  | 26.04 %       |

PSNR values above 50 dB are universally regarded as *visually indistinguishable* from the source. Even at near-saturation, the LSB modification stays well above that threshold.

---

## Running the tests

```bash
pip install -r requirements.txt
python -m pytest -v
```

Expected output: `56 passed`.

---

## Limitations & honest disclosure

- LSB steganography is **not a cipher**. Anyone who suspects a payload exists can extract it with three lines of NumPy. For confidentiality, encrypt the message *before* embedding (e.g. with `cryptography.fernet`).
- Uniform LSB embedding is detectable by **statistical steganalysis** (chi-square, RS-analysis, sample-pair analysis). Possible mitigations: pseudo-random pixel selection, edge-adaptive LSB, matrix encoding.
- Any **lossy** post-processing (re-saving as JPEG, resizing, brightness adjustment) destroys the hidden bits.

See `docs/REPORT.md` § 8 for a full security analysis.

---

## Contributing

Contributions are welcome. Please:

1. Open an issue first to discuss substantial changes.
2. Keep the public API typed and documented (Google-style docstrings).
3. Run `python -m pytest` — the suite must remain green.
4. Add a test for any new behaviour.

---

## License

Released under the **MIT License** — see [LICENSE](LICENSE).

---

## Author / Contact

| Role          | Contact                        |
|---------------|--------------------------------|
| Course        | Cybersecurity / Cryptography   |
| Instructor    | i.abusamrah@sume.edu.ps        |
| Project       | LSB Image Steganography Tool   |

---

*"The best place to hide a leaf is in a forest."* — G. K. Chesterton
