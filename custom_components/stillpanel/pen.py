"""Draws what the code of a page asks for, in whole pixels of the reader.

The code gives a list of simple shapes; here they become a picture. The same shapes give the same pixels on every
computer: corners and lines are counted in sixteenths of a pixel, nothing depends on a drawing library but the letters.
"""

from __future__ import annotations

from functools import lru_cache
import math
from pathlib import Path
import re
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .draw import _arc
from .icons import ICONS

_FONTS = Path(__file__).parent / "fonts"
Shape = tuple[Any, ...]


@lru_cache(maxsize=96)
def _font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(_FONTS / f"LiberationSans-{'Bold' if bold else 'Regular'}.ttf"), size)


def _part(whole: int, by: int) -> int:
    """Divide and drop what is left, towards zero."""
    return -(-whole // by) if whole < 0 else whole // by


@lru_cache(maxsize=4096)
def _shades(ink: int, ground: int) -> tuple[int, ...]:
    """Return the grey of a pixel for 0 to 16 sixteenths of ink on a ground."""
    return tuple(ground + _part((ink - ground) * n, 16) for n in range(17))


@lru_cache(maxsize=4096)
def _table(ink: int, ground: int) -> list[int]:
    return [*_shades(ink, ground), *([0] * 239)]


def pale(grey: int) -> int:
    """Return a grey as it looks under a window."""
    return 255 - (255 - grey) // 5


# ---- round corners


def _inside(dx: int, dy: int, r: int) -> int:
    """Return how many sixteenths of a pixel lie in a circle whose centre is dx, dy pixels away."""
    return sum((8 * dx - a) ** 2 + (8 * dy - b) ** 2 <= 64 * r * r for a in (1, 3, 5, 7) for b in (1, 3, 5, 7))


@lru_cache(maxsize=256)
def _corner(r: int, line: int) -> tuple[tuple[int, int], ...]:
    """Return for every pixel of the upper left corner how much of it is in the shape, and how much of that within its edge."""
    return tuple((_inside(r - j, r - i, r), _inside(r - j, r - i, r - line) if line and r > line and i >= line and j >= line else 0) for i in range(r) for j in range(r))


def _turns(tile: Image.Image) -> tuple[Image.Image, ...]:
    return tile, tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT), tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM), tile.transpose(Image.Transpose.ROTATE_180)


@lru_cache(maxsize=1024)
def _corners(r: int, line: int, edge: int, fill: int, ground: int) -> tuple[Image.Image, ...]:
    """Return the four corners of a box on a ground of one grey."""
    outside = _shades(edge, ground)
    return _turns(Image.frombytes("L", (r, r), bytes(_shades(fill, outside[out])[within] for out, within in _corner(r, line))))


def _box(image: Image.Image, pen: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, r: int, line: int, edge: int, fill: int | None, around: int | None = None) -> None:
    if w < 1 or h < 1:
        return
    half = min(w, h) // 2
    r = max(0, min(r, half))
    if line <= 0 or line >= half:
        edge, line = edge if line > 0 or fill is None else fill, 0
        if fill is None and edge is not None and not line:
            if w >= 1 and half:  # an edge as thick as the box
                fill = edge
            else:
                return
    places = ((x, y), (x + w - r, y), (x, y + h - r), (x + w - r, y + h - r))
    grounds = [image.crop((a, b, a + r, b + r)) for a, b in places] if r else []

    def area(a: int, b: int, c: int, d: int, grey: int) -> None:
        if c > 0 and d > 0:
            pen.rectangle((a, b, a + c - 1, b + d - 1), fill=grey)

    kept = image.crop((x, y, x + w, y + h)) if fill is None else None
    area(x, y + r, w, h - 2 * r, edge)
    if r:
        area(x + r, y, w - 2 * r, h, edge)
    if line:
        i = max(r, line)
        for a, b, c, d in ((x + line, y + i, w - 2 * line, h - 2 * i), (x + i, y + line, w - 2 * i, h - 2 * line)):
            if kept is not None:
                if c > 0 and d > 0:
                    image.paste(kept.crop((a - x, b - y, a - x + c, b - y + d)), (a, b))
            else:
                area(a, b, c, d, fill)  # type: ignore[arg-type]
    for n, (ground, place) in enumerate(zip(grounds, places, strict=False)):  # no grounds without round corners
        low, high = ground.getextrema() if around is None else (around, around)
        if low == high:
            image.paste(_corners(r, line, edge, low if fill is None else fill, low)[n], place)
            continue
        under = _turns(ground)[n].tobytes()  # something is there already: every pixel for itself
        tile = bytes(_shades(old if fill is None else fill, _shades(edge, old)[out])[within] for old, (out, within) in zip(under, _corner(r, line), strict=True))
        image.paste(_turns(Image.frombytes("L", (r, r), tile))[n], place)


# ---- lines and pictures. Points are sixteenths of a pixel


def _segment(cover: bytearray, w: int, h: int, half: int, a: tuple[int, int], b: tuple[int, int]) -> None:
    """Add a line with round ends, `half` thick to each side."""
    (ax, ay), (bx, by) = a, b
    x0, x1 = max(0, (min(ax, bx) - half - 16) >> 4), min(w, (max(ax, bx) + half + 32) >> 4)
    y0, y1 = max(0, (min(ay, by) - half - 16) >> 4), min(h, (max(ay, by) + half + 32) >> 4)
    dx, dy = bx - ax, by - ay
    square = dx * dx + dy * dy
    long = math.isqrt(square)
    full, none = max(0, half - 8), half + 8
    for y in range(y0, y1):
        vy = y * 16 + 8 - ay
        for x in range(x0, x1):
            vx = x * 16 + 8 - ax
            along = vx * dx + vy * dy
            if 0 < along < square:
                side = abs(vx * dy - vy * dx)
                v = 0 if side >= none * long else 16 if side <= full * long else none - side // long
            else:
                ex, ey = (vx - dx, vy - dy) if along > 0 else (vx, vy)
                far = ex * ex + ey * ey
                v = 0 if far >= none * none else 16 if far <= full * full else none - math.isqrt(far)
            at = y * w + x
            if v > cover[at]:
                cover[at] = min(v, 16)


def _polygon(cover: bytearray, w: int, h: int, points: list[tuple[int, int]]) -> None:
    """Add a filled shape, four lines in every pixel."""
    rows = [y for _, y in points]
    pairs = list(zip(points, [*points[1:], points[0]], strict=True))
    for y in range(max(0, min(rows) >> 4), min(h, (max(rows) >> 4) + 1)):
        part = [0] * (w + 1)
        for at in range(y * 16 + 2, y * 16 + 16, 4):
            cuts = sorted(max(0, min(w * 16, a[0] + _part((b[0] - a[0]) * (at - a[1]), b[1] - a[1]))) for a, b in pairs if (a[1] <= at) != (b[1] <= at))
            for left, right in zip(cuts[::2], cuts[1::2], strict=False):
                for x in range(left >> 4, (right + 15) >> 4):
                    part[x] += min(right, x * 16 + 16) - max(left, x * 16)
        for x in range(w):
            if (v := part[x] // 4) > cover[y * w + x]:
                cover[y * w + x] = v


def _cover(w: int, h: int, items: Any) -> Image.Image:
    """Return a picture as a mask of 0 to 16. items: (thickness, points); no thickness: filled."""
    cover = bytearray(w * h)
    for thick, points in items:
        if not thick:
            if len(points) > 2:
                _polygon(cover, w, h, points)
            continue
        half = max(1, min(2000, thick // 2))
        for a, b in zip(points, points[1:] or points, strict=False):
            _segment(cover, w, h, half, a, b)
    return Image.frombytes("L", (w, h), bytes(cover))


def _path(d: str) -> list[list[tuple[float, float]]]:
    """Return the lines of an SVG path as points: M L H V C S A Z, absolute and relative."""
    parts: list[list[tuple[float, float]]] = []
    line: list[tuple[float, float]] = []
    x = y = 0.0
    bend = None
    for op, args in re.findall(r"([MLHVCSAZmlhvcsaz])([^MLHVCSAZmlhvcsaz]*)", d):
        n = [float(v) for v in re.findall(r"-?(?:\d+\.?\d*|\.\d+)", args)]
        rel, op = op.islower(), op.upper()
        if op == "Z":
            if line:
                line.append(line[0])
                (x, y), bend = line[0], None
            continue
        size = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "A": 7}[op]
        for i in range(0, len(n) - size + 1, size):
            v, ox, oy = n[i : i + size], x if rel else 0, y if rel else 0
            if op == "A":
                x1, y1 = v[5] + ox, v[6] + oy
                line += _arc(x, y, *v[:5], x1, y1, step=0.3)
            elif op in "CS":
                p = [(v[j] + ox, v[j + 1] + oy) for j in range(0, size, 2)]
                if op == "S":
                    p.insert(0, (2 * x - bend[0], 2 * y - bend[1]) if bend else (x, y))
                (ax, ay), bend, (x1, y1) = p
                for t in (k / 8 for k in range(1, 9)):
                    a, b, c, e = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3
                    line.append((a * x + b * ax + c * bend[0] + e * x1, a * y + b * ay + c * bend[1] + e * y1))
            else:
                x1 = v[0] + ox if op != "V" else x
                y1 = v[-1] + oy if op != "H" else y
                if op == "M" and not i:
                    line = []
                    parts.append(line)
                line.append((x1, y1))
            if op not in "CS":
                bend = None
            x, y = x1, y1
    return parts


TAG = re.compile(r"<(path|circle|rect)\s([^>]*?)/?>")
"""What an icon is made of. A group is only looked through; its colour is not taken over."""


@lru_cache(maxsize=512)
def _icon(svg: str, size: int) -> Image.Image:
    """Return an icon of 24 by 24 as a mask."""
    k, items = size / 24 * 16, []

    def points(line: list[tuple[float, float]]) -> list[tuple[int, int]]:
        out: list[tuple[int, int]] = []
        for x, y in line:
            p = (round(x * k), round(y * k))
            if not out or p != out[-1]:
                out.append(p)
        return out

    for tag, attrs in TAG.findall(svg):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
        f = {key: float(v) for key, v in a.items() if key in ("cx", "cy", "r", "x", "y", "width", "height", "rx")}
        if tag == "path":
            lines = _path(a.get("d", ""))
        elif tag == "circle":
            cx, cy, r = f.get("cx", 0), f.get("cy", 0), f.get("r", 0)
            lines = [[(cx + r * math.cos(i * math.pi / 14), cy + r * math.sin(i * math.pi / 14)) for i in range(29)]]
        else:
            x, y, w, h, r = (f.get(key, 0) for key in ("x", "y", "width", "height", "rx"))
            lines = _path(f"M{x + r} {y}h{w - 2 * r}a{r} {r} 0 0 1 {r} {r}v{h - 2 * r}a{r} {r} 0 0 1 -{r} {r}h-{w - 2 * r}a{r} {r} 0 0 1 -{r} -{r}v-{h - 2 * r}a{r} {r} 0 0 1 {r} -{r}z")
        thick = max(1, round(float(a.get("stroke-width", 1.8)) * k))
        if a.get("fill") == "currentColor":
            items += [(0, points(p)) for p in lines]
        items += [(thick, points(p)) for p in lines if p]
    return _cover(size, size, items)


@lru_cache(maxsize=64)
def _drawing(w: int, h: int, items: Any) -> Image.Image:
    return _cover(w, h, [(thick, list(points)) for thick, points in items])


@lru_cache(maxsize=1024)
def _tinted(svg: str, size: int, ink: int, ground: int) -> Image.Image:
    return _icon(svg, size).point(_table(ink, ground))


def _lay(image: Image.Image, mask: Image.Image, x: int, y: int, ink: int, svg: str = "", around: int | None = None) -> None:
    """Lay a mask of 0 to 16 on the picture."""
    w, h = mask.size
    left, top, right, bottom = max(0, x), max(0, y), min(image.width, x + w), min(image.height, y + h)
    if left >= right or top >= bottom:
        return
    ground = image.crop((left, top, right, bottom))
    whole = ground.size == mask.size
    if not whole:
        mask = mask.crop((left - x, top - y, right - x, bottom - y))
    low, high = ground.getextrema()
    if low == high:
        image.paste(_tinted(svg, w, ink, low) if svg and whole else mask.point(_table(ink, low)), (left, top))
        return
    if around is not None:
        image.paste(mask.point(_table(ink, around)), (left, top), mask.point(lambda n: 255 if n else 0))
        return
    levels = mask.tobytes()
    image.paste(Image.frombytes("L", ground.size, bytes(old + _part((ink - old) * n, 16) if n else old for old, n in zip(ground.tobytes(), levels, strict=True))), (left, top))


# ---- text


def _cut(text: str, font: ImageFont.FreeTypeFont, room: float) -> str:
    """Return a line that fits, with dots for what is left out."""
    if font.getlength(text) <= room:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if font.getlength(text[:middle].rstrip() + "...") <= room else (low, middle - 1)
    return text[:low].rstrip() + "..."


def _text(image: Image.Image, pen: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, text: str, size: int, bold: bool, align: str, ink: int, wrap: bool) -> None:
    font = _font(size, bold)
    high = int(size * 1.2)
    if wrap:
        rows = [""]
        for word in text.split():
            if rows[-1] and font.getlength(f"{rows[-1]} {word}") > w:
                rows.append(word)
            else:
                rows[-1] = f"{rows[-1]} {word}".strip()
        if len(rows) > (most := max(1, h // high)):
            rows = [*rows[: most - 1], " ".join(rows[most - 1 :])]
        rows = [_cut(row, font, w) for row in rows]
    else:
        rows = [_cut(text, font, w)]
        grow = min((size * 5 // 4 - h + 1) // 2, y, image.height - y - h)  # letters higher than their place stay in its middle
        if grow > 0:
            y, h = y - grow, h + 2 * grow
    top = y + (h - high * len(rows)) // 2
    for i, row in enumerate(rows):
        free = w - font.getlength(row)
        pen.text((x + (free / 2 if align == "c" else free if align == "r" else 0), top + i * high), row, font=font, fill=ink)


def paint(image: Image.Image, shapes: list[Shape], *, x: float = 0, y: float = 0, scale: float = 1, icons: dict[str, str] | None = None, faint: bool = False) -> None:
    """Draw shapes on a picture. x, y: where their upper left corner is; scale: pixels in one unit; faint: as the ground of a window."""
    pen = ImageDraw.Draw(image)
    own = icons or {}

    def px(at: float, off: float) -> int:
        return round(off + at * scale)

    def grey(v: int) -> int:
        return pale(v) if faint else v

    for kind, a, b, w, h, *rest in shapes:
        left, top = px(a, x), px(b, y)
        wide, high = px(a + w, x) - left, px(b + h, y) - top
        if kind == "box":
            r, line, edge, fill, around = rest
            _box(image, pen, left, top, wide, high, round(r * scale), max(1, round(line * scale)) if line else 0, grey(edge), None if fill is None else grey(fill), None if around is None else grey(around))
        elif kind == "text":
            text, size, bold, align, ink, wrap = rest
            _text(image, pen, left, top, wide, high, text, max(6, round(size * scale)), bold, align, grey(ink), wrap)
        elif kind == "icon":
            name, ink = rest
            size = max(4, round(w * scale))
            svg = own.get(name) or ICONS.get(name) or ICONS["dots"]
            _lay(image, _icon(svg, size), left, top, grey(ink), svg)
        elif kind == "draw":
            items, ink, around = rest
            fine = tuple((round(thick * 16 * scale), tuple((round(u * 16 * scale), round(v * 16 * scale)) for u, v in points)) for thick, points in items)
            if wide > 0 and high > 0:
                _lay(image, _drawing(wide, high, fine), left, top, grey(ink), around=None if around is None else grey(around))
