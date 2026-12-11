"""Draw small self-made page images for the typed-contract client check. No book material.

Usage: make_pages.py <output folder> <count>
Each page is a small white image with a short rendered line and its page number, so OCR has some
text to read while the record keeps no book content.
"""

import os
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# The first TrueType font found is used; pass FONT=<path.ttf> to choose another. Fedora's serif
# path is first, then Debian/Ubuntu and DejaVu fallbacks, so a task-3.1 host can draw pages.
FONTS = [
    "/usr/share/fonts/liberation-serif-fonts/LiberationSerif-Regular.ttf",  # Fedora
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",  # Debian, Ubuntu
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def font_path() -> str:
    for path in [os.environ.get("FONT", ""), *FONTS]:
        if path and Path(path).is_file():
            return path
    raise SystemExit("no TrueType font found; pass FONT=<path.ttf>")


LINE = (
    "This generated page exists only to exercise the typed tool contract client. "
    "It carries no book content, just a sentence repeated for the harness."
)


def main() -> None:
    out, count = Path(sys.argv[1]), int(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    body = ImageFont.truetype(font_path(), 28)
    for n in range(1, count + 1):
        image = Image.new("RGB", (850, 1100), "white")
        draw = ImageDraw.Draw(image)
        y = 120
        for line in textwrap.wrap(f"Page {n}: {LINE}", 52):
            draw.text((80, y), line, font=body, fill="black")
            y += 40
        draw.text((400, 1000), str(n), font=body, fill="black")
        image.save(out / f"p{n:02d}.png")


if __name__ == "__main__":
    main()
