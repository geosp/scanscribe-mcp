"""Draw small self-made page images for the typed-contract client check. No book material.

Usage: make_pages.py <output folder> <count>
Each page is a small white image with a short rendered line and its page number, so OCR has some
text to read while the record keeps no book content.
"""

import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/liberation-serif-fonts/LiberationSerif-Regular.ttf"
LINE = (
    "This generated page exists only to exercise the typed tool contract client. "
    "It carries no book content, just a sentence repeated for the harness."
)


def main() -> None:
    out, count = Path(sys.argv[1]), int(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    body = ImageFont.truetype(FONT, 28)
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
