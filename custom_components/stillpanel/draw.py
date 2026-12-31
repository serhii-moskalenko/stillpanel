"""Draws in millimetres on a grey picture for e-ink: boxes, text, icons and the places a finger can touch.

Pillow has no smooth edges for shapes, so round corners, icons and curves are drawn four times larger, made small once
and kept. Straight edges lie on whole pixels and stay sharp.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
import io
import math
from pathlib import Path
import re
import threading
from typing import Any
import zlib

from PIL import Image, ImageChops, ImageDraw, ImageFont

from .icons import ICONS

INK, DARK, GREY, SOFT, PAPER = 0, 68, 136, 204, 255
FINE = 4
"""How much larger shapes are drawn before they are made small."""

LOCK = threading.Lock()
"""One picture at a time: fonts must not be used by two threads."""

_FONT = Path(__file__).parent / "fonts" / "Arimo.ttf"
_LEVELS = [round(v / 17) * 17 for v in range(256)]
_CODE_LEVELS = [(v >> 4) * 17 for v in range(256)]
"""As the screen of a reader does it by itself: what code draws looks the same there and here."""


@lru_cache(maxsize=96)
def _font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(_FONT), size)
    font.set_variation_by_axes([700 if bold else 400])
    return font


@lru_cache(maxsize=256)
def _corner(radius: int) -> Image.Image:
    """The upper left quarter of a filled circle."""
    big = Image.new("L", (radius * FINE, radius * FINE), 0)
    ImageDraw.Draw(big).ellipse((0, 0, 2 * radius * FINE - 1, 2 * radius * FINE - 1), fill=255)
    return big.reduce(FINE)


@lru_cache(maxsize=256)
def _shape(width: int, height: int, radius: int) -> Image.Image:
    """A rectangle with round corners as a mask."""
    mask = Image.new("L", (width, height), 255)
    if radius:
        corner = _corner(radius)
        mask.paste(corner, (0, 0))
        mask.paste(corner.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (width - radius, 0))
        mask.paste(corner.transpose(Image.Transpose.FLIP_TOP_BOTTOM), (0, height - radius))
        mask.paste(corner.transpose(Image.Transpose.ROTATE_180), (width - radius, height - radius))
    return mask


def _stroke(pen: ImageDraw.ImageDraw, points: list[tuple[float, float]], thick: float) -> None:
    """A line with round joints and ends."""
    half = thick / 2
    if len(points) > 1:
        pen.line(points, fill=255, width=max(1, round(thick)))
    for x, y in points:
        pen.ellipse((x - half, y - half, x + half, y + half), fill=255)


def _arc(x0: float, y0: float, rx: float, ry: float, turn: float, large: float, sweep: float, x1: float, y1: float, *, step: float = 0.15) -> list[tuple[float, float]]:
    """Points of an SVG arc without the first one (SVG 1.1, F.6.5)."""
    if not rx or not ry or (x0, y0) == (x1, y1):
        return [(x1, y1)]
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    dx, dy = (x0 - x1) / 2, (y0 - y1) / 2
    px, py = c * dx + s * dy, c * dy - s * dx
    grow = math.sqrt(max(1, px * px / rx / rx + py * py / ry / ry))
    rx, ry = rx * grow, ry * grow
    top = max(0, rx * rx * ry * ry - rx * rx * py * py - ry * ry * px * px)
    k = math.sqrt(top / (rx * rx * py * py + ry * ry * px * px)) * (-1 if large == sweep else 1)
    cx, cy = k * rx * py / ry, -k * ry * px / rx
    mx, my = c * cx - s * cy + (x0 + x1) / 2, s * cx + c * cy + (y0 + y1) / 2
    a = math.atan2((py - cy) / ry, (px - cx) / rx)
    d = math.atan2((-py - cy) / ry, (-px - cx) / rx) - a
    if sweep and d < 0:
        d += 2 * math.pi
    elif not sweep and d > 0:
        d -= 2 * math.pi
    n = max(2, math.ceil(abs(d) / step))
    at = [(rx * math.cos(a + d * i / n), ry * math.sin(a + d * i / n)) for i in range(1, n)]
    return [(mx + c * u - s * v, my + s * u + c * v) for u, v in at] + [(x1, y1)]


def _path(d: str) -> list[list[tuple[float, float]]]:
    """The lines of an SVG path as points: M L H V C S A Z, absolute and relative."""
    parts: list[list[tuple[float, float]]] = []
    line: list[tuple[float, float]] = []
    x = y = 0.0
    bend = None
    for op, args in re.findall(r"([MLHVCSAZmlhvcsaz])([^MLHVCSAZmlhvcsaz]*)", d):
        n = [float(v) for v in re.findall(r"-?(?:\d+\.?\d*|\.\d+)", args)]
        rel, op = op.islower(), op.upper()
        if op == "Z":
            line.append(line[0])
            (x, y), bend = line[0], None
            continue
        size = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "A": 7}[op]
        for i in range(0, len(n), size):
            v, ox, oy = n[i : i + size], x if rel else 0, y if rel else 0
            if op == "A":
                x1, y1 = v[5] + ox, v[6] + oy
                line += _arc(x, y, *v[:5], x1, y1)
            elif op in "CS":
                p = [(v[j] + ox, v[j + 1] + oy) for j in range(0, size, 2)]
                if op == "S":
                    p.insert(0, (2 * x - bend[0], 2 * y - bend[1]) if bend else (x, y))
                (ax, ay), bend, (x1, y1) = p
                for t in (k / 12 for k in range(1, 13)):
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


@lru_cache(maxsize=512)
def _icon(name: str, size: int) -> Image.Image:
    """An icon as a mask."""
    big = Image.new("L", (size * FINE, size * FINE), 0)
    pen, k = ImageDraw.Draw(big), size * FINE / 24
    for tag, attrs in re.findall(r"<(path|circle|rect)\s([^>]*?)/?>", ICONS[name]):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
        f = {key: float(v) for key, v in a.items() if key in ("cx", "cy", "r", "x", "y", "width", "height", "rx")}
        if tag == "path":
            lines = _path(a["d"])
        elif tag == "circle":
            lines = [[(f["cx"] + f["r"] * math.cos(i * math.pi / 24), f["cy"] + f["r"] * math.sin(i * math.pi / 24)) for i in range(49)]]
        else:
            x, y, w, h, r = f["x"], f["y"], f["width"], f["height"], f.get("rx", 0)
            lines = _path(f"M{x + r} {y}h{w - 2 * r}a{r} {r} 0 0 1 {r} {r}v{h - 2 * r}a{r} {r} 0 0 1 -{r} {r}h-{w - 2 * r}a{r} {r} 0 0 1 -{r} -{r}v-{h - 2 * r}a{r} {r} 0 0 1 {r} -{r}z")
        for line in lines:
            points = [(x * k, y * k) for x, y in line]
            if a.get("fill") == "currentColor" and len(points) > 2:
                pen.polygon(points, fill=255)
            _stroke(pen, points, float(a.get("stroke-width", 1.8)) * k)
    return big.reduce(FINE)


@dataclass(frozen=True, slots=True)
class Area:
    """A place that can be touched, in pixels. press: it turns black under the finger."""

    id: str
    x: int
    y: int
    w: int
    h: int
    r: int
    press: bool
    action: tuple[Any, ...]


def name_of(action: tuple[Any, ...]) -> str:
    """Return the short name of an action that a reader sends back."""
    return hashlib.blake2s(repr(action).encode(), digest_size=6).hexdigest()


class Canvas:
    """A part of the picture. x, y, w, h and sizes of text are millimetres, from the upper left corner of the part."""

    def __init__(self, w: float, h: float, scale: float, *, inside: Canvas | None = None, x: float = 0, y: float = 0) -> None:
        """Begin an empty picture, or a part of the picture `inside`."""
        self.w, self.h, self.scale = w, h, scale
        self.coded = False
        self.x, self.y = x, y
        if inside is None:
            self.image = Image.new("L", (max(1, round(w * scale)), max(1, round(h * scale))), PAPER)
            self.areas: list[Area] = []
            self.pen = ImageDraw.Draw(self.image)
        else:
            self.image, self.areas, self.pen = inside.image, inside.areas, inside.pen

    def part(self, x: float, y: float, w: float, h: float) -> Canvas:
        """Return a part of this one."""
        return Canvas(w, h, self.scale, inside=self, x=self.x + x, y=self.y + y)

    def _rect(self, x: float, y: float, w: float, h: float) -> tuple[int, int, int, int]:
        left, top = round((self.x + x) * self.scale), round((self.y + y) * self.scale)
        return left, top, round((self.x + x + w) * self.scale) - left, round((self.y + y + h) * self.scale) - top

    def px(self, size: float) -> int:
        """Return millimetres as whole pixels, at least one."""
        return max(1, round(size * self.scale))

    def box(self, x: float, y: float, w: float, h: float, r: float = 0, *, line: float = 0, edge: int = INK, fill: int | None = PAPER) -> None:
        """Draw a rectangle. line: thickness of its edge, 0 for none; fill None leaves what is there."""
        left, top, width, height = self._rect(x, y, w, h)
        if width < 1 or height < 1:
            return
        radius = min(round(r * self.scale), width // 2, height // 2)
        if line:
            thick = min(self.px(line), width // 2, height // 2)
            if fill is None:
                ring = _shape(width, height, radius).copy()
                if width > 2 * thick and height > 2 * thick:
                    inner = _shape(width - 2 * thick, height - 2 * thick, max(0, radius - thick))
                    ring.paste(0, (thick, thick), inner)
                self.image.paste(edge, (left, top), ring)
                return
            self.image.paste(edge, (left, top), _shape(width, height, radius))
            left, top, width, height, radius = left + thick, top + thick, width - 2 * thick, height - 2 * thick, max(0, radius - thick)
            if width < 1 or height < 1:
                return
        if fill is not None:
            self.image.paste(fill, (left, top), _shape(width, height, radius))

    def dashes(self, x: float, y: float, w: float, h: float) -> None:
        """Draw a dashed frame: a place that still needs something."""
        left, top, width, height = self._rect(x, y, w, h)
        thick, dash = self.px(0.3), self.px(1.4)
        for at in range(0, width, 2 * dash):
            for row in (top, top + height - thick):
                self.pen.rectangle((left + at, row, min(left + at + dash, left + width) - 1, row + thick - 1), fill=INK)
        for at in range(0, height, 2 * dash):
            for column in (left, left + width - thick):
                self.pen.rectangle((column, top + at, column + thick - 1, min(top + at + dash, top + height) - 1), fill=INK)

    def width(self, text: str, size: float, bold: bool = True) -> float:
        """Return how wide a text is."""
        return _font(self.px(size), bold).getlength(text) / self.scale

    def text(self, x: float, y: float, w: float, h: float, text: Any, size: float, *, bold: bool = False, align: str = "l", color: int = INK, struck: bool = False) -> float:
        """Write one line in the middle of the height; what is too long ends with dots. Returns its width."""
        text = " ".join(str(text).split())
        font, room = _font(self.px(size), bold), w * self.scale
        if not text or room < 2:
            return 0
        if font.getlength(text) > room + 0.5:
            low, high = 0, len(text)
            while low < high:
                middle = (low + high + 1) // 2
                low, high = (middle, high) if font.getlength(text[:middle].rstrip() + "…") <= room else (low, middle - 1)
            text = text[:low].rstrip() + "…"
        long = font.getlength(text)
        left = (self.x + x) * self.scale + (0 if align == "l" else (room - long) / 2 if align == "c" else room - long)
        middle = (self.y + y + h / 2) * self.scale
        capital = -font.getbbox("H", anchor="ls")[1]
        base = round(middle + capital / 2)
        self.pen.text((round(left), base), text, fill=color, font=font, anchor="ls")
        if struck:
            thick = self.px(0.3)
            row = base - round(capital * 0.4)
            self.pen.rectangle((round(left), row, round(left + long), row + thick - 1), fill=color)
        return long / self.scale

    def wrap(self, w: float, text: str, size: float, most: int = 4, *, bold: bool = False) -> list[str]:
        """Split a text into lines; the last one takes what is left."""
        rows: list[str] = []
        for word in str(text).split():
            if rows and self.width(f"{rows[-1]} {word}", size, bold) <= w:
                rows[-1] += f" {word}"
            else:
                rows.append(word)
        if len(rows) > most:
            rows[most - 1] = " ".join(rows[most - 1 :])
        return rows[:most]

    def lines(self, x: float, y: float, w: float, text: str, size: float, most: int = 4, *, bold: bool = False, align: str = "c", color: int = INK) -> float:
        """Write a longer text on several lines. Returns the height it took."""
        rows = self.wrap(w, text, size, most, bold=bold)
        for i, row in enumerate(rows):
            self.text(x, y + i * size * 1.3, w, size * 1.3, row, size, bold=bold, align=align, color=color)
        return len(rows) * size * 1.3

    def icon(self, name: str, x: float, y: float, size: float, color: int = INK) -> None:
        """Draw an icon; x and y are its upper left corner."""
        left, top, _, _ = self._rect(x, y, size, size)
        self.image.paste(color, (left, top), _icon(name if name in ICONS else "dots", max(4, self.px(size))))

    def curve(self, x: float, y: float, w: float, h: float, points: list[tuple[float, float]], thick: float) -> None:
        """Draw a line through points; both numbers of a point are 0 to 1."""
        left, top, width, height = self._rect(x, y, w, h)
        if width < 2 or height < 2 or len(points) < 2:
            return
        big = Image.new("L", (width * FINE, height * FINE), 0)
        edge = self.px(thick) * FINE / 2 + 1
        at = [(edge + a * (width * FINE - 2 * edge), edge + b * (height * FINE - 2 * edge)) for a, b in points]
        _stroke(ImageDraw.Draw(big), at, thick * self.scale * FINE)
        self.image.paste(INK, (left, top), big.reduce(FINE))

    def ray(self, cx: float, cy: float, near: float, far: float, turn: float, thick: float) -> None:
        """Draw a piece of a line from a centre outwards: hands and marks of a clock. turn: degrees from the top."""
        left, top, size, _ = self._rect(cx - far - thick, cy - far - thick, 2 * (far + thick), 2 * (far + thick))
        big, k, middle = Image.new("L", (size * FINE, size * FINE), 0), self.scale * FINE, size * FINE / 2
        dx, dy = math.sin(math.radians(turn)), -math.cos(math.radians(turn))
        _stroke(ImageDraw.Draw(big), [(middle + dx * near * k, middle + dy * near * k), (middle + dx * far * k, middle + dy * far * k)], thick * k)
        self.image.paste(INK, (left, top), big.reduce(FINE))

    def touch(self, x: float, y: float, w: float, h: float, *action: Any, r: float = 0, press: bool = True) -> None:
        """Let a finger start an action here. A later place lies over an earlier one."""
        left, top, width, height = self._rect(x, y, w, h)
        self.areas.append(Area(name_of(action), left, top, width, height, round(r * self.scale), press, action))

    def button(self, x: float, y: float, w: float, h: float, *action: Any, text: str = "", icon: str = "", on: bool = False, size: float = 3.7, pic: float = 6, enabled: bool = True, after: bool = False) -> None:
        """Draw a button with an icon, a text or both; black when it is on. after: the icon follows the text."""
        ink = PAPER if on else INK if enabled else GREY
        self.box(x, y, w, h, 1.8, line=0.35, edge=INK if enabled else GREY, fill=INK if on else PAPER)
        pic = min(pic, h * 0.7, w * 0.8) if icon else 0
        gap = 1.2 if icon and text else 0
        long = min(self.width(text, size) if text else 0, w - 1.6 - pic - gap)
        left = x + (w - long - pic - gap) / 2
        if icon:
            self.icon(icon, left + (long + gap if after else 0), y + (h - pic) / 2, pic, ink)
        if text:
            self.text(left + (0 if after else pic + gap), y, long + 0.1, h, text, size, bold=True, color=ink)
        if action and enabled:
            self.touch(x, y, w, h, *action, r=1.8)

    def veil(self) -> None:
        """Make everything drawn so far pale and untouchable: the ground under a window."""
        self.image.paste(self.image.point([255 - (255 - v) // 5 for v in range(256)]))
        self.areas.clear()

    def picture(self) -> Image.Image:
        """Return the picture in the 16 greys of e-ink."""
        return self.image.point(_CODE_LEVELS if self.coded else _LEVELS)


def png(image: Image.Image) -> bytes:
    """Return a small PNG with 16 greys."""
    small = image.point([v // 17 for v in range(256)]).convert("L")
    small.putpalette([v for level in range(16) for v in (level * 17,) * 3])
    out = io.BytesIO()
    small.save(out, "PNG", bits=4, compress_level=6)
    return out.getvalue()


def packed(image: Image.Image) -> bytes:
    """Return the grey bytes of a picture, row by row, compressed with zlib."""
    return zlib.compress(image.tobytes(), 6)


def changes(old: Image.Image, new: Image.Image, most: int = 4) -> list[tuple[int, int, int, int]]:
    """Return the rectangles (x, y, w, h) that differ, few and not much larger than needed."""
    differ = ImageChops.difference(old, new)
    if not (whole := differ.getbbox()):
        return []
    step = 16
    found: list[list[int]] = []
    for top in range(whole[1] - whole[1] % step, whole[3], step):
        row = differ.crop((0, top, differ.width, min(top + step, differ.height)))
        box = row.getbbox()
        while box:
            # one row can hold several changes far from each other
            piece = row.crop((box[0], 0, row.width, row.height))
            columns = piece.resize((piece.width, 1), Image.Resampling.BOX).point(lambda v: 255 if v else 0)
            data, end, gap = columns.tobytes(), 0, 0
            for i, v in enumerate(data):
                if v:
                    end, gap = i + 1, 0
                elif (gap := gap + 1) > 3 * step:
                    break
            exact = piece.crop((0, 0, end or piece.width, piece.height)).getbbox() or (0, 0, piece.width, piece.height)
            found.append([box[0] + exact[0], top + exact[1], box[0] + exact[2], top + exact[3]])
            start = box[0] + max(end, 1) + 3 * step
            if start >= row.width:
                break
            rest = row.crop((start, 0, row.width, row.height)).getbbox()
            box = (rest[0] + start, *rest[1:]) if rest else None
    return [(a, b, c - a, d - b) for a, b, c, d in _joined(found, most)]


def _joined(boxes: list[list[int]], most: int) -> list[list[int]]:
    """Join boxes that are close; then the pairs that waste least, until few are left."""

    def size(b: list[int]) -> int:
        return (b[2] - b[0]) * (b[3] - b[1])

    def both(a: list[int], b: list[int]) -> list[int]:
        return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]

    out: list[list[int]] = []
    for box in boxes:
        again = True
        while again:
            again = False
            for other in out:
                together = both(box, other)
                if size(together) <= (size(box) + size(other)) * 5 // 4 + 600:
                    out.remove(other)
                    box, again = together, True
                    break
        out.append(box)
    while len(out) > most:
        _, i, j = min((size(both(a, b)) - size(a) - size(b), i, j) for i, a in enumerate(out) for j, b in enumerate(out) if i < j)
        together = both(out[i], out[j])
        out = [b for k, b in enumerate(out) if k not in (i, j)] + [together]
    return out
