"""Draw self-made two-column test pages for the Docling GPU check. No book material.

Usage: make_pages.py <output folder> <count>
Each page is 1700 x 2200 pixels: a heading, two columns of four paragraphs, a page number.
"""

import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/liberation-serif-fonts/LiberationSerif-Regular.ttf"
PARAGRAPH = (
    "The test harness renders this paragraph for page {n}. It describes a small garden "
    "where tomatoes, beans and squash grow in raised beds, watered each morning before the "
    "sun climbs over the fence. Column {c} continues the note about soil, compost and rain."
)


def main() -> None:
    out, count = Path(sys.argv[1]), int(sys.argv[2])
    body, head = ImageFont.truetype(FONT, 30), ImageFont.truetype(FONT, 46)
    for n in range(1, count + 1):
        image = Image.new("RGB", (1700, 2200), "white")
        draw = ImageDraw.Draw(image)
        draw.text((150, 140), f"Section {n}: Garden notes", font=head, fill="black")
        for column, x in ((1, 150), (2, 900)):
            y = 280
            for _ in range(4):
                for line in textwrap.wrap(PARAGRAPH.format(n=n, c=column), 38):
                    draw.text((x, y), line, font=body, fill="black")
                    y += 40
                y += 30
        draw.text((820, 2080), str(n), font=body, fill="black")
        image.save(out / f"p{n:02d}.png")


if __name__ == "__main__":
    main()
