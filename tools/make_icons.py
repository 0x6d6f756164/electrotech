"""Draws the small arrow icons used by the Qt stylesheet (combo boxes and spin boxes): ui/icons/arrow_{down,up}_{theme}.png

    python tools/make_icons.py        (needs Pillow; the generated PNG files are part of the project, users do not need to run this)
"""
import sys
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ui import theme                                   # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "ui" / "icons"
SIZE, SCALE = 24, 8                                     # drawn 8x bigger then shrunk: smooth edges


def chevron(color, up=False):
    big = SIZE * SCALE
    img = Image.new("RGBA", (big, big), ImageColor.getrgb(color) + (0,))        # transparent but ALREADY the arrow's color: no dark fringe when shrinking
    d = ImageDraw.Draw(img)
    y1, y2 = (15, 9) if up else (9, 15)
    points = [(x * SCALE, y * SCALE) for x, y in ((6, y1), (12, y2), (18, y1))]
    d.line(points, fill=color, width=int(2.6 * SCALE), joint="curve")
    for x, y in (points[0], points[-1]):                # round line ends
        r = 1.3 * SCALE
        d.ellipse((x - r, y - r, x + r, y + r), fill=color)
    return img.reduce(SCALE)                           # box filter: plain averaging, no ringing around the edges


def main():
    OUT.mkdir(exist_ok=True)
    for name in theme.THEME_NAMES:
        color = theme.palette(name)["text"]
        for direction in ("down", "up"):
            chevron(color, up=direction == "up").save(OUT / f"arrow_{direction}_{name}.png")
    print("icons written to", OUT)


if __name__ == "__main__":
    main()
