"""Drawing kit for the profile film: camera, type, speed lines, impacts, transitions."""

import glob
import math
import random
from functools import cache

from PIL import Image, ImageDraw, ImageFont

W, H, SS = 960, 540, 2  # drawn at 2x, then scaled down for smooth edges
INK, BG, PANEL, LINE = "#05060e", "#0b0d1a", "#141832", "#333a66"
WHITE, FG, DIM = "#f7f8ff", "#c3c9e8", "#7079a6"
CYAN, PINK, AMBER, GREEN = "#2fe3ff", "#ff3d86", "#ffc43a", "#3df28c"
VIOLET = "#7a4dff"
SKIN, SKIN_SHADE = "#b97a50", "#7c4a38"

_FONTS = {
    "mono": ("/System/Library/Fonts/Menlo.ttc", 0),
    "bold": ("/System/Library/Fonts/Menlo.ttc", 1),
    "display": ("/System/Library/Fonts/Supplemental/Impact.ttf", 0),
    "jp": ((glob.glob("/System/Library/Fonts/*W8.ttc") or ["/System/Library/Fonts/Hiragino Sans GB.ttc"])[0], 0),
}  # fmt: skip


@cache
def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path, index = _FONTS[name]
    return ImageFont.truetype(path, max(size, 1), index=index)


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def ease(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def out(x: float) -> float:
    return 1 - (1 - clamp(x)) ** 4


def back(x: float) -> float:
    """Ease out with an overshoot: things land, go a little too far, settle."""
    x = clamp(x) - 1
    return 1 + 2.7 * x**3 + 1.7 * x**2


def mix(a: str, b: str, amount: float) -> str:
    ca, cb = (tuple(int(c[i : i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    k = clamp(amount)
    return "#" + "".join(f"{round(x + (y - x) * k):02x}" for x, y in zip(ca, cb, strict=True))


def along(points, amount: float) -> tuple[float, float]:
    """The point `amount` (0 to 1) of the way along a path."""
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:], strict=False)]
    left = clamp(amount) * sum(lengths)
    for (a, b), length in zip(zip(points, points[1:], strict=False), lengths, strict=True):
        if left <= length and length:
            k = left / length
            return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
        left -= length
    return points[-1]


def part(points, amount: float) -> list[tuple[float, float]]:
    """The first `amount` (0 to 1) of a path, with its corners."""
    total = sum(math.dist(a, b) for a, b in zip(points, points[1:], strict=False))
    run, kept = 0.0, [points[0]]
    for a, b in zip(points, points[1:], strict=False):
        run += math.dist(a, b)
        if run >= total * amount:
            break
        kept.append(b)
    return [*kept, along(points, amount)]


def shake(t: float, since: float, power: float = 14, length: float = 0.45) -> tuple[float, float]:
    """Camera offset after a hit at `since`: hard at first, gone after `length`."""
    age = t - since
    if not 0 <= age < length:
        return 0.0, 0.0
    k = power * (1 - age / length) ** 2
    return k * math.sin(age * 95), k * math.cos(age * 78)


class Canvas:
    """Everything is placed in a 960x540 space, seen through a camera."""

    def __init__(self, bg: str = BG) -> None:
        self.image = Image.new("RGB", (W * SS, H * SS), bg)
        self.draw = ImageDraw.Draw(self.image)
        self.cam()

    def cam(self, zoom: float = 1.0, cx: float = W / 2, cy: float = H / 2, dx: float = 0, dy: float = 0) -> None:
        """Look at (cx, cy); dx and dy move the picture (shake)."""
        self.zoom, self.cx, self.cy, self.dx, self.dy = zoom, cx, cy, dx, dy

    def at(self, x: float, y: float) -> tuple[float, float]:
        return (
            ((x - self.cx) * self.zoom + W / 2 + self.dx) * SS,
            ((y - self.cy) * self.zoom + H / 2 + self.dy) * SS,
        )

    def size(self, n: float) -> float:
        return n * self.zoom * SS

    def text(self, x, y, value, size=14, fill=FG, face="mono", anchor="lm", stroke=0, edge=INK) -> None:
        self.draw.text(
            self.at(x, y), value, font=font(face, round(self.size(size))), fill=fill,
            anchor=anchor, stroke_width=round(self.size(stroke)), stroke_fill=edge,
        )  # fmt: skip

    def line(self, points, fill=LINE, width=2.0) -> None:
        self.draw.line([self.at(*p) for p in points], fill=fill, width=max(1, round(self.size(width))), joint="curve")

    def poly(self, points, fill, edge=None, width=2.0) -> None:
        pts = [self.at(*p) for p in points]
        self.draw.polygon(pts, fill=fill)
        if edge:
            self.draw.line([*pts, pts[0], pts[1]], fill=edge, width=max(1, round(self.size(width))), joint="curve")

    def box(self, x0, y0, x1, y1, fill=PANEL, edge=LINE, radius=8, width=1.5) -> None:
        self.draw.rounded_rectangle(
            (*self.at(x0, y0), *self.at(x1, y1)), self.size(radius), fill=fill,
            outline=edge, width=max(1, round(self.size(width))),
        )  # fmt: skip

    def oval(self, x, y, rx, ry=None, fill=None, edge=None, width=2.0) -> None:
        ry = rx if ry is None else ry
        self.draw.ellipse(
            (*self.at(x - rx, y - ry), *self.at(x + rx, y + ry)), fill=fill, outline=edge,
            width=max(1, round(self.size(width))),
        )  # fmt: skip

    # --- the anime part -------------------------------------------------------

    def card(self, x0, y0, x1, y1, edge=LINE, fill=PANEL, lean=0, width=2.0) -> None:
        """A panel with cut corners (top left, bottom right)."""
        k = min(14, (y1 - y0) / 3)
        pts = [(x0 + k, y0), (x1, y0), (x1, y1 - k), (x1 - k, y1), (x0, y1), (x0, y0 + k)]
        self.poly([(x + lean * (y1 - y) / (y1 - y0), y) for x, y in pts], fill, edge, width)

    def slam(self, x, y, value, size, t, fill=WHITE, anchor="mm", face="display", ghost=True) -> None:
        """Type that drops in huge, lands with colour fringes, then settles."""
        if t < 0:
            return
        k = back(t / 0.22)
        s = size * (1 + 1.6 * (1 - k))
        split = (0.11 * (1 - out(t / 0.5)) + 0.024) * size
        if ghost:
            self.text(x - split, y + split * 0.5, value, s, PINK, face, anchor)
            self.text(x + split, y - split * 0.5, value, s, CYAN, face, anchor)
        self.text(x, y, value, s, fill, face, anchor)

    def burst(self, x, y, t, color, n=34, inner=120, seed=1, length=0.4) -> None:
        """Focus lines: long wedges that point at (x, y). Redrawn every 2nd frame."""
        if not 0 <= t < length:
            return
        rnd = random.Random(seed * 1000 + int(t * 8))
        k = 1 - t / length
        for i in range(n):
            a = math.tau * (i + rnd.random() * 0.8) / n
            r0 = inner * (0.8 + rnd.random() * 0.9) / max(k, 0.25)
            wide = (0.006 + rnd.random() * 0.02) * k
            far = 1150
            self.poly(
                [
                    (x + math.cos(a) * r0, y + math.sin(a) * r0),
                    (x + math.cos(a - wide) * far, y + math.sin(a - wide) * far),
                    (x + math.cos(a + wide) * far, y + math.sin(a + wide) * far),
                ],
                color,
            )

    def streaks(self, t, colors, n=26, speed=2600, seed=3, y0=0, y1=H, lean=0.0) -> None:
        """Horizontal speed lines rushing past."""
        rnd = random.Random(seed)
        for _ in range(n):
            y = y0 + rnd.random() * (y1 - y0)
            long = 120 + rnd.random() * 420
            rush = speed * (0.6 + rnd.random() * 0.8)
            x = W + 100 - (t * rush + rnd.random() * 1700) % (W + long + 250)
            h = 0.6 + rnd.random() * 2.6
            color = colors[rnd.randrange(len(colors))]
            self.poly([(x, y), (x + long, y - h + lean * long), (x + long, y + h + lean * long)], color)

    def star(self, x, y, r, color, t=0.0, points=11, edge=None) -> None:
        """A jagged impact star."""
        rnd = random.Random(points)
        pts = []
        for i in range(points * 2):
            a = math.tau * i / (points * 2) + t
            k = r * ((0.8 + 0.45 * rnd.random()) if i % 2 else 0.46)
            pts.append((x + math.cos(a) * k, y + math.sin(a) * k))
        self.poly(pts, color, edge, 3)

    def beam(self, points, color, t, width=7.0) -> None:
        """A live energy line: wide dark glow, colour, white core, pulsing."""
        f = 1 + 0.25 * math.sin(int(t * 8) * 2)
        self.line(points, mix(BG, color, 0.28), width * 2.4 * f)
        self.line(points, color, width * f)
        self.line(points, mix(color, WHITE, 0.8), width * 0.4)

    def wave(self, x0, x1, y, amplitude, t, color, width=2.0) -> None:
        pts = []
        for x in range(int(x0), int(x1) + 1, 3):
            k = (x - x0) / (x1 - x0)
            w = math.sin(k * 42 - t * 14) * 0.6 + math.sin(k * 97 + t * 19) * 0.4
            pts.append((x, y + amplitude * math.sin(math.pi * k) * w))
        self.line(pts, color, width)

    def halftone(self, x0, y0, x1, y1, color, step=16, grow=0.0) -> None:
        """Comic dots that get bigger to the right."""
        for j in range(int((y1 - y0) / step) + 1):
            for i in range(int((x1 - x0) / step) + 1):
                x, y = x0 + (i + (j % 2) / 2) * step, y0 + j * step
                r = step * 0.46 * clamp((x - x0) / (x1 - x0) + grow)
                if r > 0.8:
                    self.oval(x, y, r, fill=color)

    def bars(self, k: float = 1.0, size: int = 46) -> None:
        """Cinema bars."""
        h = size * SS * k
        self.draw.rectangle((0, 0, W * SS, h), fill=INK)
        self.draw.rectangle((0, H * SS - h, W * SS, H * SS), fill=INK)


def slash(c: Canvas, t: float, length: float, colors=(PINK, CYAN, INK)) -> None:
    """Diagonal blades cross the screen: 0 to half covers it, half to 1 uncovers."""
    c.cam()
    for i, color in enumerate(colors):
        k = clamp((t / length - i * 0.07) / 0.8)
        lead, tail = -320 + 1640 * out(k * 1.5), -320 + 1640 * ease((k - 0.45) / 0.55)
        if lead > tail:
            c.poly([(tail + 160, 0), (lead + 160, 0), (lead - 160, H), (tail - 160, H)], color)
