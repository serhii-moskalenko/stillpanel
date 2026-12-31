"""Draws the icon of the integration: a reader with a clock. Usage: python3 docs/icon.py"""
from pathlib import Path

from PIL import Image, ImageDraw

BLUE, INK, PAPER = (0, 122, 158, 255), (24, 28, 32, 255), (247, 246, 240, 255)


def icon(size):
    """Draw four times larger, then make it small."""
    k = size * 4 / 256
    image = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)

    def box(x0, y0, x1, y1, r, fill):
        pen.rounded_rectangle((x0 * k, y0 * k, x1 * k, y1 * k), r * k, fill=fill)

    def line(x0, y0, x1, y1, w, fill):
        pen.line((x0 * k, y0 * k, x1 * k, y1 * k), fill=fill, width=round(w * k))
        for x, y in ((x0, y0), (x1, y1)):
            pen.ellipse(((x - w / 2) * k, (y - w / 2) * k, (x + w / 2) * k, (y + w / 2) * k), fill=fill)

    box(38, 4, 218, 252, 30, INK)
    box(56, 22, 200, 216, 10, PAPER)
    pen.ellipse((84 * k, 38 * k, 172 * k, 126 * k), outline=INK, width=round(9 * k))
    line(128, 82, 128, 58, 9, INK)
    line(128, 82, 146, 92, 9, INK)
    box(70, 146, 122, 200, 10, BLUE)
    box(134, 146, 186, 200, 10, PAPER)
    pen.rounded_rectangle((134 * k, 146 * k, 186 * k, 200 * k), 10 * k, outline=INK, width=round(7 * k))
    box(108, 230, 148, 238, 4, PAPER)
    return image.resize((size, size), Image.LANCZOS)


folder = Path(__file__).parent.parent / "custom_components/stillpanel/brand"
folder.mkdir(exist_ok=True)
icon(256).save(folder / "icon.png")
icon(512).save(folder / "icon@2x.png")
