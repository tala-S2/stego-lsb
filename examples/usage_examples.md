# Usage examples

This page collects a handful of recipes that exercise every feature of `stego-lsb`. Each example assumes you are at the project root with the dependencies installed (`pip install -r requirements.txt`).

---

## 1. Hide a short string in a PNG

```bash
python -m src.cli encode \
    --input  examples/cover.png \
    --message "Meet me at midnight." \
    --output examples/stego.png
```

Output:

```
OK: hid 20 bytes inside examples/stego.png
```

---

## 2. Hide the contents of a text file

When the message is longer than a shell command line can comfortably hold (or contains binary characters), use `--message-file`:

```bash
echo "The launch codes are 8675309. — H." > /tmp/note.txt

python -m src.cli encode \
    --input  examples/cover.png \
    --message-file /tmp/note.txt \
    --output examples/stego.png
```

---

## 3. Decode a stego image

Print the recovered text to stdout:

```bash
python -m src.cli decode --input examples/stego.png
```

Or write it to disk:

```bash
python -m src.cli decode --input examples/stego.png --output /tmp/recovered.txt
diff /tmp/note.txt /tmp/recovered.txt        # ← must produce zero output
```

---

## 4. Run the full analysis report

```bash
python -m src.cli analyze \
    --cover examples/cover.png \
    --stego examples/stego.png \
    --message-file /tmp/note.txt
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

---

## 5. Programmatic use

```python
from src.encoder import encode
from src.decoder import decode
from src.image_io import load_image, save_image
from src.metrics import build_report

# 1) Load the cover.
cover = load_image("examples/cover.png")

# 2) Embed.
stego = encode(cover, "hidden in plain sight")

# 3) Save (must be PNG).
save_image(stego, "examples/stego.png")

# 4) Recover.
restored_cover = load_image("examples/stego.png")
print(decode(restored_cover))   # → "hidden in plain sight"

# 5) Quality report.
report = build_report(
    cover, restored_cover,
    decoded_message=decode(restored_cover),
    original_message="hidden in plain sight",
)
print(report.to_text())
```

---

## 6. Handling capacity overflow gracefully

```python
from src.encoder import encode
from src.exceptions import CapacityError
from src.image_io import load_image

cover = load_image("examples/cover.png")
big_message = "x" * 1_000_000

try:
    encode(cover, big_message)
except CapacityError as exc:
    print(f"Need {exc.required_bits} bits, only have {exc.available_bits}.")
    # Need 8000064 bits, only have 49152.
```

---

## 7. Verbose logging during a run

```bash
python -m src.cli --verbose encode \
    --input examples/cover.png \
    --message "trace me" \
    --output /tmp/stego.png
```

Logging is routed through Python's standard `logging` module, so downstream applications can capture or redirect it normally.

---

## 8. Running the tests

```bash
python -m pytest -v
```

Expected output: 56 tests pass in well under a second.

---

## 9. Generating a synthetic cover image (for quick experiments)

When you do not have a real image at hand, the snippet below writes a 128 × 128 random-noise PNG that is large enough for short-message demos:

```python
import numpy as np
from PIL import Image

rng = np.random.default_rng(42)
arr = rng.integers(0, 256, size=(128, 128, 3), dtype=np.uint8)
Image.fromarray(arr, "RGB").save("examples/cover.png")
```
