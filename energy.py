"""Stroomprijs (Tibber) en actueel verbruik (P1-meter) ophalen."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import requests

from config import Config

LOGGER = logging.getLogger(__name__)
CET = ZoneInfo("Europe/Amsterdam")

# Prijs per uur (total = incl. belastingen en BTW) voor vandaag en morgen.
_TIBBER_QUERY = """
query {
  viewer {
    homes {
      currentSubscription {
        priceInfo {
          current { total startsAt }
          today { total startsAt }
          tomorrow { total startsAt }
        }
      }
    }
  }
}
"""


@dataclass(frozen=True)
class PriceInfo:
    price_now: float | None = None
    price_avg_next_4h: float | None = None


def _parse_datetime(raw) -> datetime | None:
    if not raw:
        return None
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(CET)


def _parse_price_info(payload: dict, now: datetime) -> PriceInfo:
    homes = (((payload.get("data") or {}).get("viewer") or {}).get("homes")) or []
    price_info: dict = {}
    for home in homes:
        price_info = (
            ((home or {}).get("currentSubscription") or {}).get("priceInfo") or {}
        )
        if price_info:
            break
    if not price_info:
        raise RuntimeError("Geen priceInfo gevonden in Tibber-respons")

    def parse_slot(item) -> tuple[datetime, float] | None:
        if not isinstance(item, dict) or item.get("total") is None:
            return None
        start = _parse_datetime(item.get("startsAt"))
        if start is None:
            return None
        try:
            total = float(item["total"])
        except (TypeError, ValueError):
            return None
        return start, total

    current_slot = parse_slot(price_info.get("current"))
    price_now = current_slot[1] if current_slot else None
    current_hour = now.astimezone(CET).replace(minute=0, second=0, microsecond=0)

    slots: dict[datetime, float] = {}
    for key in ("today", "tomorrow"):
        for item in price_info.get(key) or []:
            parsed = parse_slot(item)
            if parsed:
                slots[parsed[0]] = parsed[1]

    # "Gemiddeld 4 uur" = het lopende uur plus de drie volgende uurprijzen.
    upcoming = [
        total for start, total in sorted(slots.items()) if start >= current_hour
    ][:4]
    if not upcoming and current_slot:
        upcoming = [current_slot[1]]

    if price_now is None and upcoming:
        price_now = upcoming[0]

    average = sum(upcoming) / len(upcoming) if upcoming else None
    return PriceInfo(price_now=price_now, price_avg_next_4h=average)


def fetch_tibber_prices(config: Config, now: datetime | None = None) -> PriceInfo:
    if not config.tibber_token:
        raise RuntimeError("TIBBER_TOKEN ontbreekt in .env")

    response = requests.post(
        config.tibber_url,
        json={"query": _TIBBER_QUERY},
        headers={
            "Authorization": f"Bearer {config.tibber_token}",
            "Content-Type": "application/json",
        },
        timeout=config.tibber_timeout,
    )
    response.raise_for_status()
    payload = response.json()
    errors = payload.get("errors")
    if errors:
        raise RuntimeError(
            "Tibber API-fout: "
            + "; ".join(str(error.get("message", error)) for error in errors)
        )
    return _parse_price_info(payload, now or datetime.now(CET))


def fetch_power_w(config: Config) -> float:
    response = requests.get(config.p1_url, timeout=config.p1_timeout)
    response.raise_for_status()
    payload = response.json()
    value = payload.get("active_power_w")
    if value is None:
        raise RuntimeError("active_power_w ontbreekt in P1-respons")
    return float(value)
