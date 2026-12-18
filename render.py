"""Rendert het dashboard als 800x480 1-bits PNG (puur zwart/wit).

Indeling (met zwarte kaderlijnen):

    +----------------------+-------------------------------+
    | WEER (symbool, temp, | MYRA (bericht)                |
    | omschrijving)  1/3   |                        2/3    |
    +----------------------+-------------------------------+
    | AGENDA (max. 4 regels: datum - dag - tijd - tekst)     |
    +----------------+------------------+------------------+
    | STROOMPRIJS NU | GEMIDDELD 4 UUR  | VERBRUIK NU      |
    +----------------+------------------+------------------+
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from agenda import CET, AgendaItem
from icons import draw_weather_icon
from weather import Weather

WIDTH = 800
HEIGHT = 480
MARGIN = 10
GAP = 8
BLACK = 0
WHITE = 255
FRAME_WIDTH = 3
INNER_PADDING = 12
TITLE_FONT_SIZE = 15

ROW1_HEIGHT = 150
ROW2_HEIGHT = 178
ROW3_HEIGHT = 116
AGENDA_ROWS = 4
AGENDA_ROW_HEIGHT = 34
MYRA_MAX_LINES = 5
MYRA_LINE_HEIGHT = 22
REFRESH_FONT_SIZE = 12


@dataclass
class DashboardData:
    weather: Weather = field(default_factory=Weather)
    myra_message: str = ""
    agenda: list[AgendaItem] = field(default_factory=list)
    price_now: float | None = None
    price_avg_4h: float | None = None
    power_w: float | None = None
    generated_at: datetime | None = None
    errors: dict[str, str] = field(default_factory=dict)


_FONT_DIRS = [
    Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/truetype/liberation"),
    Path("/usr/share/fonts/truetype/liberation2"),
    Path("/usr/local/share/fonts"),
    Path("/Library/Fonts"),
    Path("/System/Library/Fonts/Supplemental"),
]
_BOLD_FONTS = (
    "arialbd.ttf",
    "segoeuib.ttf",
    "DejaVuSans-Bold.ttf",
    "LiberationSans-Bold.ttf",
)


def _find_font_file(names: tuple[str, ...]) -> str | None:
    for directory in _FONT_DIRS:
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return str(candidate)
    return None


@lru_cache(maxsize=None)
def _font(size: int):
    """Vet lettertype: alle dashboardteksten zijn bold voor e-ink-leesbaarheid."""
    path = _find_font_file(_BOLD_FONTS)
    if path:
        return ImageFont.truetype(path, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # oudere Pillow-versies kennen geen size-argument
        return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Tekst-hulpfuncties
# ---------------------------------------------------------------------------
def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    """Wrapt tekst op pixelbreedte; lange woorden worden hard afgebroken."""
    lines: list[str] = []
    for paragraph in (text or "").splitlines():
        words = paragraph.split()
        if not words:
            continue
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if draw.textlength(candidate, font=font) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = ""
            while draw.textlength(word, font=font) > max_width:
                cut = len(word) - 1
                while cut > 1 and draw.textlength(word[:cut], font=font) > max_width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            current = word
        if current:
            lines.append(current)
    return lines


def _fit_lines(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font,
    max_width: int,
    max_lines: int,
) -> list[str]:
    """Beperkt het aantal regels en zet een ellipsis op de laatste regel."""
    if len(lines) <= max_lines:
        return lines
    fitted = lines[:max_lines]
    last = fitted[-1]
    while last and draw.textlength(last + "…", font=font) > max_width:
        last = last[:-1]
    fitted[-1] = last.rstrip() + "…"
    return fitted


def _ellipsize(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> str:
    if draw.textlength(text, font=font) <= max_width:
        return text
    shortened = text.rstrip()
    while shortened and draw.textlength(shortened + "…", font=font) > max_width:
        shortened = shortened[:-1]
    return shortened.rstrip() + "…"


def _format_price(value: float | None) -> str:
    if value is None:
        return "€ --,--"
    return f"€ {value:.3f}".replace(".", ",")


def _format_power(value: float | None) -> str:
    if value is None:
        return "-- W"
    return f"{value:.0f} W"


# ---------------------------------------------------------------------------
# Layout-hulpfuncties
# ---------------------------------------------------------------------------
def _row_positions() -> tuple[int, int, int]:
    row1_y = MARGIN
    row2_y = row1_y + ROW1_HEIGHT + GAP
    row3_y = row2_y + ROW2_HEIGHT + GAP
    return row1_y, row2_y, row3_y


def _split_columns(
    y0: int, height: int, ratios: tuple[int, ...]
) -> list[tuple[int, int, int, int]]:
    """Verdeelt de bruikbare breedte in kolommen volgens de opgegeven verhouding."""
    usable_width = WIDTH - 2 * MARGIN
    total = usable_width - GAP * (len(ratios) - 1)
    unit = total / sum(ratios)
    boxes: list[tuple[int, int, int, int]] = []
    x = MARGIN
    for index, ratio in enumerate(ratios):
        if index == len(ratios) - 1:
            width = (WIDTH - MARGIN) - x
        else:
            width = int(round(unit * ratio))
        boxes.append((x, y0, x + width, y0 + height))
        x += width + GAP
    return boxes


# ---------------------------------------------------------------------------
# Frames tekenen
# ---------------------------------------------------------------------------
def _draw_frame(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    title: str,
) -> None:
    x0, y0, x1, _ = box
    draw.rectangle(box, outline=BLACK, width=FRAME_WIDTH)
    draw.text(
        (x0 + INNER_PADDING, y0 + 6),
        title,
        font=_font(TITLE_FONT_SIZE),
        fill=BLACK,
    )
    line_y = y0 + 28
    draw.line(
        (x0 + INNER_PADDING, line_y, x1 - INNER_PADDING, line_y),
        fill=BLACK,
        width=1,
    )


def _draw_weather(
    draw: ImageDraw.ImageDraw,
    image: Image.Image,
    box: tuple[int, int, int, int],
    weather: Weather,
) -> None:
    _draw_frame(draw, box, "WEER")
    x0, y0, x1, _ = box

    icon = draw_weather_icon(weather.image, size=72)
    image.paste(icon, (x0 + 14, y0 + 44))

    temp_text = (
        "--°C" if weather.temperature is None else f"{weather.temperature:.0f}°C"
    )
    draw.text(
        (x0 + 98, y0 + 46),
        temp_text,
        font=_font(42),
        fill=BLACK,
    )

    description = weather.description
    if not description and weather.temperature is None:
        description = "Geen weerdata"
    if description:
        text_x = x0 + 98
        max_width = x1 - INNER_PADDING - text_x
        small_font = _font(17)
        lines = _wrap_text(draw, description, small_font, max_width)
        lines = _fit_lines(draw, lines, small_font, max_width, 2)
        for index, line in enumerate(lines):
            draw.text(
                (text_x, y0 + 100 + index * 20),
                line,
                font=small_font,
                fill=BLACK,
            )


def _draw_myra(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    message: str,
    refreshed_at: datetime | None = None,
) -> None:
    _draw_frame(draw, box, "MYRA")
    x0, y0, x1, _ = box

    # Laatste verversingstijd, klein rechts in de kop van het MYRA-frame.
    moment = refreshed_at or datetime.now(CET)
    stamp_text = f"refresh: {moment.strftime('%d-%m-%Y %H:%M')}"
    stamp_font = _font(REFRESH_FONT_SIZE)
    stamp_width = draw.textlength(stamp_text, font=stamp_font)
    draw.text(
        (int(round(x1 - INNER_PADDING - stamp_width)), y0 + 9),
        stamp_text,
        font=stamp_font,
        fill=BLACK,
    )

    font = _font(18)
    text_x = x0 + INNER_PADDING
    max_width = x1 - INNER_PADDING - text_x

    text = message.strip() if message else "Geen bericht van Myra."
    lines = _wrap_text(draw, text, font, max_width)
    lines = _fit_lines(draw, lines, font, max_width, MYRA_MAX_LINES)
    for index, line in enumerate(lines):
        draw.text(
            (text_x, y0 + 35 + index * MYRA_LINE_HEIGHT),
            line,
            font=font,
            fill=BLACK,
        )


def _draw_agenda(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    items: list[AgendaItem],
    error: str = "",
) -> None:
    _draw_frame(draw, box, "AGENDA")
    x0, y0, x1, _ = box
    font = _font(17)
    top = y0 + 36

    if error and not items:
        draw.text((x0 + INNER_PADDING, top), "Agenda niet beschikbaar", font=font, fill=BLACK)
        return
    if not items:
        draw.text((x0 + INNER_PADDING, top), "Geen agendapunten", font=font, fill=BLACK)
        return

    date_x = x0 + INNER_PADDING
    day_x = x0 + 72
    time_x = x0 + 112
    summary_x = x0 + 196
    max_summary_width = x1 - INNER_PADDING - summary_x

    for index, item in enumerate(items[:AGENDA_ROWS]):
        row_y = top + index * AGENDA_ROW_HEIGHT
        draw.text((date_x, row_y), item.date_text, font=font, fill=BLACK)
        draw.text((day_x, row_y), item.day_text, font=font, fill=BLACK)
        draw.text((time_x, row_y), item.time_text, font=font, fill=BLACK)
        summary = _ellipsize(draw, item.summary, font, max_summary_width)
        draw.text((summary_x, row_y), summary, font=font, fill=BLACK)


def _draw_metric(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    title: str,
    value: str,
    subtitle: str = "",
) -> None:
    _draw_frame(draw, box, title)
    x0, y0, x1, _ = box

    value_font = _font(34)
    value_width = draw.textlength(value, font=value_font)
    draw.text(
        (int(round(x0 + (x1 - x0 - value_width) / 2)), y0 + 37),
        value,
        font=value_font,
        fill=BLACK,
    )
    if subtitle:
        sub_font = _font(14)
        sub_width = draw.textlength(subtitle, font=sub_font)
        draw.text(
            (int(round(x0 + (x1 - x0 - sub_width) / 2)), y0 + 86),
            subtitle,
            font=sub_font,
            fill=BLACK,
        )


def render_dashboard(data: DashboardData) -> Image.Image:
    """Bouwt het volledige dashboard als 800x480 1-bits Image."""
    image = Image.new("1", (WIDTH, HEIGHT), WHITE)
    draw = ImageDraw.Draw(image)

    row1_y, row2_y, row3_y = _row_positions()
    weather_box, myra_box = _split_columns(row1_y, ROW1_HEIGHT, (1, 2))
    agenda_box = (MARGIN, row2_y, WIDTH - MARGIN, row2_y + ROW2_HEIGHT)
    price_box, average_box, power_box = _split_columns(
        row3_y, ROW3_HEIGHT, (1, 1, 1)
    )

    _draw_weather(draw, image, weather_box, data.weather)
    _draw_myra(
        draw,
        myra_box,
        data.myra_message,
        data.generated_at or datetime.now(CET),
    )
    _draw_agenda(draw, agenda_box, data.agenda, data.errors.get("agenda", ""))
    _draw_metric(
        draw, price_box, "STROOMPRIJS NU", _format_price(data.price_now), "per kWh"
    )
    _draw_metric(
        draw,
        average_box,
        "GEMIDDELD 4 UUR",
        _format_price(data.price_avg_4h),
        "per kWh",
    )
    _draw_metric(draw, power_box, "VERBRUIK NU", _format_power(data.power_w), "P1-meter")
    return image


def save_png(image: Image.Image, path: Path) -> Path:
    """Schrijft de PNG atomair weg, zodat de server nooit een half bestand ziet."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(path.name + ".tmp")
    image.save(temp_path, format="PNG")
    os.replace(temp_path, path)
    return path
