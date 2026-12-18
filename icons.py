"""Zelfgetekende 1-bits weersymbolen voor het e-ink dashboard.

De symbolen worden met PIL getekend als zwarte lijnen op een witte achtergrond
(mode ``"1"``), zodat er geen grijstinten ontstaan en geen externe
afbeeldingsbestanden nodig zijn. De namen volgen het ``image``-veld van de
Weerlive API (bijv. ``zonnig``, ``halfbewolkt``, ``regen``, ``nachtbewolkt``).
"""
from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageDraw

ICON_SIZE = 72
THICKNESS = 3


def _mask() -> Image.Image:
    """Leeg 8-bits masker: 255 = inkt, 0 = achtergrond."""
    return Image.new("L", (ICON_SIZE, ICON_SIZE), 0)


def _inset(
    bbox: tuple[float, float, float, float], amount: float
) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = bbox
    return (x0 + amount, y0 + amount, x1 - amount, y1 - amount)


def _add_ring(ink: Image.Image, bbox: tuple[float, float, float, float]) -> Image.Image:
    """Voegt de omlijning van een cirkel/vorm toe aan het inktmasker."""
    outer = _mask()
    coords = tuple(int(round(value)) for value in bbox)
    radius = max(1, (coords[2] - coords[0]) // 2)
    ImageDraw.Draw(outer).rounded_rectangle(coords, radius=radius, fill=255)

    inner = _mask()
    ibox = _inset(bbox, THICKNESS)
    if ibox[2] > ibox[0] and ibox[3] > ibox[1]:
        icoords = tuple(int(round(value)) for value in ibox)
        ImageDraw.Draw(inner).rounded_rectangle(
            icoords, radius=max(1, radius - THICKNESS), fill=255
        )
    return ImageChops.lighter(ink, ImageChops.subtract(outer, inner))


def _cloud(
    ink: Image.Image,
    box: tuple[float, float, float, float],
    cover: bool = True,
) -> Image.Image:
    """Wolkenomlijning opgebouwd uit overlappende pillen.

    Met ``cover=True`` wordt alles wat achter de wolk zit (bijv. een zon of
    maan) afgedekt, zodat de wolk echt op de voorgrond staat.
    """
    x0, y0, x1, y1 = box
    width = x1 - x0
    height = y1 - y0
    pills = [
        ((x0, y0 + 0.48 * height, x1, y1), 0.26 * height),
        ((x0 + 0.02 * width, y0 + 0.30 * height, x0 + 0.46 * width, y0 + 0.80 * height), 0.25 * height),
        ((x0 + 0.24 * width, y0, x0 + 0.78 * width, y0 + 0.62 * height), 0.31 * height),
        ((x0 + 0.56 * width, y0 + 0.18 * height, x1 - 0.02 * width, y0 + 0.72 * height), 0.27 * height),
    ]
    outer = _mask()
    inner = _mask()
    draw_outer = ImageDraw.Draw(outer)
    draw_inner = ImageDraw.Draw(inner)

    for bbox, radius in pills:
        coords = tuple(int(round(value)) for value in bbox)
        rounded = max(1, int(round(radius)))
        draw_outer.rounded_rectangle(coords, radius=rounded, fill=255)
        ibox = _inset(bbox, THICKNESS)
        if ibox[2] > ibox[0] and ibox[3] > ibox[1]:
            icoords = tuple(int(round(value)) for value in ibox)
            draw_inner.rounded_rectangle(
                icoords, radius=max(1, rounded - THICKNESS), fill=255
            )

    outline = ImageChops.subtract(outer, inner)
    if cover:
        ink = ImageChops.multiply(ink, ImageChops.invert(outer))
    return ImageChops.lighter(ink, outline)


def _sun(
    ink: Image.Image, cx: float = 34.0, cy: float = 32.0, radius: float = 12.0
) -> Image.Image:
    ink = _add_ring(ink, (cx - radius, cy - radius, cx + radius, cy + radius))
    rays = _mask()
    draw = ImageDraw.Draw(rays)
    for angle in range(0, 360, 45):
        radians = math.radians(angle)
        start = radius + 5
        end = radius + 12
        draw.line(
            (
                int(round(cx + math.cos(radians) * start)),
                int(round(cy + math.sin(radians) * start)),
                int(round(cx + math.cos(radians) * end)),
                int(round(cy + math.sin(radians) * end)),
            ),
            fill=255,
            width=THICKNESS,
        )
    return ImageChops.lighter(ink, rays)


def _moon(
    ink: Image.Image, box: tuple[float, float, float, float] = (14, 12, 58, 56)
) -> Image.Image:
    x0, y0, x1, y1 = box
    width = x1 - x0
    height = y1 - y0
    outer = _mask()
    ImageDraw.Draw(outer).ellipse((int(x0), int(y0), int(x1), int(y1)), fill=255)
    cut = _mask()
    ImageDraw.Draw(cut).ellipse(
        (
            int(x0 + 0.32 * width),
            int(y0 - 0.10 * height),
            int(x1 + 0.28 * width),
            int(y1 - 0.14 * height),
        ),
        fill=255,
    )
    crescent = ImageChops.subtract(outer, cut)
    return ImageChops.lighter(ink, crescent)


def _rain(ink: Image.Image) -> Image.Image:
    drops = _mask()
    draw = ImageDraw.Draw(drops)
    for x in (22, 36, 50):
        draw.line((x + 4, 48, x, 62), fill=255, width=THICKNESS)
    return ImageChops.lighter(ink, drops)


def _snow(ink: Image.Image) -> Image.Image:
    flakes = _mask()
    draw = ImageDraw.Draw(flakes)
    for cx, cy in ((22, 58), (38, 62), (54, 58)):
        draw.line((cx - 4, cy, cx + 4, cy), fill=255, width=2)
        draw.line((cx, cy - 4, cx, cy + 4), fill=255, width=2)
        draw.line((cx - 3, cy - 3, cx + 3, cy + 3), fill=255, width=2)
        draw.line((cx - 3, cy + 3, cx + 3, cy - 3), fill=255, width=2)
    return ImageChops.lighter(ink, flakes)


def _hail(ink: Image.Image) -> Image.Image:
    dots = _mask()
    draw = ImageDraw.Draw(dots)
    for cx, cy in ((22, 58), (36, 62), (50, 58)):
        draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=255)
    return ImageChops.lighter(ink, dots)


def _thunder(ink: Image.Image) -> Image.Image:
    bolt = _mask()
    ImageDraw.Draw(bolt).polygon(
        [(38, 44), (27, 60), (36, 60), (32, 70), (47, 54), (38, 54), (43, 44)],
        fill=255,
    )
    return ImageChops.lighter(ink, bolt)


def _mist(ink: Image.Image) -> Image.Image:
    lines = _mask()
    draw = ImageDraw.Draw(lines)
    for y, x0, x1 in ((16, 12, 60), (28, 8, 64), (40, 14, 58), (52, 10, 62)):
        draw.line((x0, y, x1, y), fill=255, width=THICKNESS)
    return ImageChops.lighter(ink, lines)


def draw_weather_icon(name: str, size: int = ICON_SIZE) -> Image.Image:
    """Geeft het weersymbool voor een Weerlive ``image``-naam als 1-bits Image."""
    key = (name or "").strip().lower()
    ink = _mask()

    if key == "zonnig":
        ink = _sun(ink)
    elif key == "helderenacht":
        ink = _moon(ink)
    elif key in ("lichtbewolkt", "halfbewolkt"):
        ink = _sun(ink, cx=24, cy=24, radius=10)
        ink = _cloud(ink, (20, 26, 68, 58))
    elif key in ("nachtbewolkt", "wolkennacht"):
        ink = _moon(ink, box=(8, 8, 42, 42))
        ink = _cloud(ink, (22, 28, 68, 60))
    elif key in ("regen", "buien", "halfbewolkt_regen"):
        ink = _cloud(ink, (8, 8, 64, 42))
        ink = _rain(ink)
    elif key == "sneeuw":
        ink = _cloud(ink, (8, 8, 64, 42))
        ink = _snow(ink)
    elif key == "hagel":
        ink = _cloud(ink, (8, 8, 64, 42))
        ink = _hail(ink)
    elif key == "bliksem":
        ink = _cloud(ink, (8, 8, 64, 42))
        ink = _thunder(ink)
    elif key in ("mist", "nachtmist"):
        ink = _mist(ink)
    else:
        ink = _cloud(ink, (8, 14, 64, 48))

    # Masker (255 = inkt) omzetten naar 1-bits beeld: 0 = zwart, 255 = wit.
    binary = ink.point(lambda pixel: 255 if pixel > 127 else 0)
    image = ImageChops.invert(binary).convert("1")
    if size != ICON_SIZE:
        image = image.resize((size, size), Image.Resampling.NEAREST)
    return image
