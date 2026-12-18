"""Actueel weer ophalen via de Weerlive API (KNMI-data).

De oude endpoints (``delen.php`` / ``json-data-10min.php``) worden uitgefaseerd;
dit script gebruikt de v2-API:

    https://weerlive.nl/api/weerlive_api_v2.php?key=<KEY>&locatie=<PLAATS>

De response bevat een ``liveweer``-array met onder andere ``temp`` (graden
Celsius), ``samenv`` (korte omschrijving) en ``image`` (naam van het symbool).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import requests

from config import Config

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Weather:
    temperature: float | None = None
    description: str = ""
    image: str = ""
    place: str = ""


def fetch_weather(config: Config) -> Weather:
    if not config.weerlive_key:
        raise RuntimeError("WEERLIVE_KEY ontbreekt in .env")

    response = requests.get(
        config.weerlive_url,
        params={"key": config.weerlive_key, "locatie": config.weerlive_locatie},
        timeout=10,
    )
    response.raise_for_status()
    payload = response.json()

    live = payload.get("liveweer") or []
    if isinstance(live, list):
        live = live[0] if live else {}
    if not isinstance(live, dict) or not live:
        raise RuntimeError("Weerlive-respons bevat geen liveweer-gegevens")

    raw_temp = live.get("temp")
    try:
        temperature = float(raw_temp) if raw_temp not in (None, "") else None
    except (TypeError, ValueError):
        temperature = None

    return Weather(
        temperature=temperature,
        description=str(live.get("samenv") or "").strip(),
        image=str(live.get("image") or "").strip().lower(),
        place=str(live.get("plaats") or "").strip(),
    )
