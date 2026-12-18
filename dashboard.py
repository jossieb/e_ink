#!/usr/bin/env python3
"""Bouwt het 800x480 e-ink dashboard als puur zwart/wit PNG.

Haalt weer (Weerlive), een bericht van Myra (Aura MRM), de agenda (CalDAV),
de stroomprijs (Tibber) en het verbruik (P1-meter) op, rendert het dashboard
en schrijft de PNG weg naar ``OUTPUT_PATH`` (zie ``.env.example``).

Gebruik:
    python dashboard.py                 # ophalen, renderen en afleveren
    python dashboard.py --demo          # voorbeelddata, niet publiceren
    python dashboard.py --no-publish    # wel ophalen/renderen, niet verifiëren
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

import requests

from agenda import CET, AgendaItem, fetch_agenda
from config import BASE_DIR, Config, load_config
from energy import fetch_power_w, fetch_tibber_prices
from myra import fetch_myra_message
from render import DashboardData, render_dashboard, save_png
from weather import Weather, fetch_weather

LOGGER = logging.getLogger("e_ink")


def build_dashboard(config: Config) -> DashboardData:
    """Haalt alle bronnen op; een falende bron levert een fallback-frame op."""
    errors: dict[str, str] = {}

    weather = Weather()
    try:
        weather = fetch_weather(config)
    except Exception as exc:  # noqa: BLE001 - dashboard moet altijd getekend worden
        errors["weather"] = str(exc)
        LOGGER.warning("Weer ophalen mislukt: %s", exc)

    myra_message = ""
    try:
        myra_message = fetch_myra_message(config)
    except Exception as exc:  # noqa: BLE001
        errors["myra"] = str(exc)
        LOGGER.warning("Myra-bericht ophalen mislukt: %s", exc)

    agenda_items: list[AgendaItem] = []
    try:
        agenda_items = fetch_agenda(config)
    except Exception as exc:  # noqa: BLE001
        errors["agenda"] = str(exc)
        LOGGER.warning("Agenda ophalen mislukt: %s", exc)

    price_now: float | None = None
    price_avg: float | None = None
    try:
        prices = fetch_tibber_prices(config)
        price_now = prices.price_now
        price_avg = prices.price_avg_next_4h
    except Exception as exc:  # noqa: BLE001
        errors["tibber"] = str(exc)
        LOGGER.warning("Tibber-prijzen ophalen mislukt: %s", exc)

    power_w: float | None = None
    try:
        power_w = fetch_power_w(config)
    except Exception as exc:  # noqa: BLE001
        errors["p1"] = str(exc)
        LOGGER.warning("P1-meter uitlezen mislukt: %s", exc)

    return DashboardData(
        weather=weather,
        myra_message=myra_message,
        agenda=agenda_items,
        price_now=price_now,
        price_avg_4h=price_avg,
        power_w=power_w,
        errors=errors,
    )


def verify_delivery(output: Path, config: Config) -> bool:
    """Controleert of de webserver de zojuist weggeschreven PNG serveert."""
    if not config.serve_url:
        return True
    try:
        local_bytes = output.read_bytes()
        response = requests.get(config.serve_url, timeout=10)
        response.raise_for_status()
        if response.content == local_bytes:
            LOGGER.info("Dashboard geverifieerd op %s", config.serve_url)
            return True
        LOGGER.warning(
            "Bestand op %s wijkt af van %s (wijst OUTPUT_PATH naar de juiste map?)",
            config.serve_url,
            output,
        )
    except Exception as exc:  # noqa: BLE001 - verificatie is best-effort
        LOGGER.warning("Verificatie via %s mislukt: %s", config.serve_url, exc)
    return False


def demo_data() -> DashboardData:
    """Voorbeelddata om de layout te bekijken zonder credentials."""
    now = datetime.now(CET)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    agenda = [
        AgendaItem(
            day.replace(hour=14, minute=0),
            day.replace(hour=15, minute=0),
            False,
            "Tandarts in Het Klooster",
        ),
        AgendaItem(
            day + timedelta(days=1),
            day + timedelta(days=2),
            True,
            "Verjaardag van de familie",
        ),
        AgendaItem(
            day + timedelta(days=2, hours=9, minutes=30),
            day + timedelta(days=2, hours=10, minutes=30),
            False,
            "Overleg Aura Hub met het hele team",
        ),
        AgendaItem(
            day + timedelta(days=3, hours=19, minutes=0),
            day + timedelta(days=3, hours=21, minutes=0),
            False,
            "Etentje in Rotterdam",
        ),
    ]
    return DashboardData(
        weather=Weather(
            temperature=9.9,
            description="Zwaar bewolkt",
            image="bewolkt",
            place="Vlaardingen",
        ),
        myra_message=(
            "Goedemorgen Jos! Vandaag staat er een verjaardag op de kalender, "
            "vergeet niet te feliciteren. De stroomprijs is tussen 14:00 en "
            "16:00 het laagst: een mooi moment voor de wasmachine. Verder "
            "blijft het droog tot ongeveer 21:00 uur."
        ),
        agenda=agenda,
        price_now=0.2854,
        price_avg_4h=0.3012,
        power_w=236.0,
    )


def _configure_logging(log_file: Path | None) -> None:
    """Logt naar stderr (als dat bestaat) en optioneel naar een roterend bestand.

    Onder ``pythonw.exe`` (Windows-taakplanner) en cron/systemd kan stderr
    ontbreken; het logbestand uit ``LOG_FILE`` blijft dan over.
    """
    handlers: list[logging.Handler] = []
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    if log_file is not None:
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            handlers.append(
                RotatingFileHandler(
                    log_file, maxBytes=200_000, backupCount=1, encoding="utf-8"
                )
            )
        except OSError:
            pass
    if not handlers:
        handlers.append(logging.NullHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bouwt het Myra e-ink dashboard (800x480, 1-bits PNG)."
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Gebruik voorbeelddata en publiceer niet (handig voor layout-test).",
    )
    parser.add_argument(
        "--output",
        help="Pad voor de PNG (overschrijft OUTPUT_PATH uit .env).",
    )
    parser.add_argument(
        "--no-publish",
        action="store_true",
        help="Sla de PNG alleen lokaal op en voer geen serververificatie uit.",
    )
    parser.add_argument(
        "--log-file",
        help="Logbestand (overschrijft LOG_FILE uit .env).",
    )
    args = parser.parse_args(argv)

    config = load_config()
    log_file = Path(args.log_file).expanduser() if args.log_file else config.log_file
    _configure_logging(log_file)

    if args.demo:
        output = Path(args.output) if args.output else BASE_DIR / "demo_myra.png"
        image = render_dashboard(demo_data())
        save_png(image, output)
        LOGGER.info("Demo-dashboard opgeslagen: %s", output)
        return 0

    data = build_dashboard(config)
    image = render_dashboard(data)
    output = Path(args.output) if args.output else config.output_path
    save_png(image, output)
    LOGGER.info(
        "Dashboard opgeslagen: %s (%dx%d, 1-bits)",
        output,
        image.width,
        image.height,
    )

    if not args.no_publish:
        verify_delivery(output, config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
