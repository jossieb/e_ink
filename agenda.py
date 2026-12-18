"""Agenda-items ophalen via Home Assistant of CalDAV.

Twee bronnen worden ondersteund:

* **Home Assistant** (voorkeur): ``GET /api/calendars`` en
  ``GET /api/calendars/<entity_id>?start=...&end=...`` met een long-lived
  access token (``HOME_ASSISTANT_URL`` + ``HOME_ASSISTANT_TOKEN``).
* **CalDAV** (iCloud): met de ``caldav``-bibliotheek en
  ``CALDAV_URL``/``CALDAV_USERNAME``/``CALDAV_PASSWORD``.

``fetch_agenda`` kiest met ``AGENDA_SOURCE=auto`` automatisch voor Home
Assistant zodra dat is ingesteld, anders voor CalDAV. In beide gevallen worden
de agenda's samengevoegd en de eerstvolgende vier items teruggegeven.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import caldav
import requests

from config import Config

LOGGER = logging.getLogger(__name__)
CET = ZoneInfo("Europe/Amsterdam")
DAY_NAMES = ("ma", "di", "wo", "do", "vr", "za", "zo")
MAX_ITEMS = 4


@dataclass(frozen=True)
class AgendaItem:
    start: datetime
    end: datetime
    all_day: bool
    summary: str

    @property
    def date_text(self) -> str:
        return self.start.strftime("%d-%m")

    @property
    def day_text(self) -> str:
        return DAY_NAMES[self.start.weekday()]

    @property
    def time_text(self) -> str:
        return "hele dag" if self.all_day else self.start.strftime("%H:%M")


def _to_local(value) -> tuple[datetime, bool]:
    """Zet een icalendar-datum/tijd om naar CET; geeft (datetime, all_day)."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=CET), False
        return value.astimezone(CET), False
    if isinstance(value, date):
        return datetime.combine(value, time.min, tzinfo=CET), True
    raise ValueError(f"Onbekende datumwaarde: {value!r}")


def _component(event):
    """Haalt het VEVENT-component uit een caldav-event (compatibel 2.x/3.x)."""
    for attr in ("icalendar_component", "component"):
        try:
            comp = getattr(event, attr)
        except Exception:  # noqa: BLE001 - eigenschap kan afhankelijk van versie falen
            comp = None
        if comp is not None:
            return comp
    for attr in ("icalendar_instance", "get_icalendar_instance"):
        try:
            value = getattr(event, attr)
            calendar_data = value() if callable(value) else value
        except Exception:  # noqa: BLE001
            continue
        if calendar_data is not None:
            vevents = calendar_data.walk("VEVENT")
            if vevents:
                return vevents[0]
    raise ValueError("Geen VEVENT gevonden in CalDAV-object")


def _parse_event(event) -> AgendaItem | None:
    comp = _component(event)
    status = str(comp.get("STATUS") or "").strip().upper()
    if status == "CANCELLED":
        return None

    dtstart = comp.get("DTSTART")
    if dtstart is None:
        return None
    start, all_day = _to_local(dtstart.dt)

    end = None
    dtend = comp.get("DTEND")
    if dtend is not None:
        end, _ = _to_local(dtend.dt)
    elif comp.get("DURATION") is not None:
        try:
            end = start + comp.get("DURATION").dt
        except Exception:  # noqa: BLE001 - ongeldige duur negeren
            end = None
    if end is None or end <= start:
        end = start + (timedelta(days=1) if all_day else timedelta(hours=1))

    summary = " ".join(str(comp.get("SUMMARY") or "").split()) or "(geen titel)"
    return AgendaItem(start=start, end=end, all_day=all_day, summary=summary)


def fetch_agenda(
    config: Config, now: datetime | None = None, limit: int = MAX_ITEMS
) -> list[AgendaItem]:
    """Haalt de agenda op via de geconfigureerde bron (HA of CalDAV)."""
    source = (config.agenda_source or "auto").strip().lower()
    if source == "ha":
        return fetch_agenda_ha(config, now=now, limit=limit)
    if source == "caldav":
        return fetch_agenda_caldav(config, now=now, limit=limit)
    if config.home_assistant_url and config.home_assistant_token:
        return fetch_agenda_ha(config, now=now, limit=limit)
    return fetch_agenda_caldav(config, now=now, limit=limit)


def _parse_ha_moment(value) -> tuple[datetime, bool] | None:
    """Zet een HA ``start``/``end``-object om naar (CET-datetime, all_day)."""
    if not isinstance(value, dict):
        return None
    if value.get("dateTime"):
        raw = str(value["dateTime"]).strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            moment = datetime.fromisoformat(raw)
        except ValueError:
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=CET)
        return moment.astimezone(CET), False
    if value.get("date"):
        try:
            day = date.fromisoformat(str(value["date"]).strip())
        except ValueError:
            return None
        return datetime.combine(day, time.min, tzinfo=CET), True
    return None


def _parse_ha_event(event) -> AgendaItem | None:
    if not isinstance(event, dict):
        return None
    status = str(event.get("status") or "").strip().upper()
    if status == "CANCELLED":
        return None

    start_parsed = _parse_ha_moment(event.get("start"))
    if start_parsed is None:
        return None
    start, all_day = start_parsed

    end_parsed = _parse_ha_moment(event.get("end"))
    end = end_parsed[0] if end_parsed else None
    if end is None or end <= start:
        end = start + (timedelta(days=1) if all_day else timedelta(hours=1))

    summary = " ".join(str(event.get("summary") or "").split()) or "(geen titel)"
    return AgendaItem(start=start, end=end, all_day=all_day, summary=summary)


def fetch_agenda_ha(
    config: Config, now: datetime | None = None, limit: int = MAX_ITEMS
) -> list[AgendaItem]:
    """Agenda via de Home Assistant calendar-API (REST, Bearer-token)."""
    if not (config.home_assistant_url and config.home_assistant_token):
        raise RuntimeError(
            "HOME_ASSISTANT_URL of HOME_ASSISTANT_TOKEN ontbreekt in .env"
        )

    now = (now or datetime.now(CET)).astimezone(CET)
    window_start = datetime.combine(now.date(), time.min, tzinfo=CET)
    window_end = now + timedelta(days=max(1, config.agenda_days_ahead))

    base_url = config.home_assistant_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {config.home_assistant_token}",
        "Content-Type": "application/json",
    }
    timeout = config.home_assistant_timeout

    response = requests.get(f"{base_url}/api/calendars", headers=headers, timeout=timeout)
    if response.status_code == 401:
        raise RuntimeError("Home Assistant weigert het token (401)")
    response.raise_for_status()
    calendars = response.json() or []

    wanted = {name.strip().lower() for name in config.home_assistant_calendars}
    selected: list[tuple[str, str]] = []
    for calendar in calendars:
        if not isinstance(calendar, dict):
            continue
        entity_id = str(calendar.get("entity_id") or "").strip()
        name = str(calendar.get("name") or entity_id).strip()
        if not entity_id:
            continue
        if wanted and entity_id.lower() not in wanted and name.lower() not in wanted:
            continue
        selected.append((entity_id, name))

    def load_events(entry: tuple[str, str]) -> list:
        entity_id, _ = entry
        response = requests.get(
            f"{base_url}/api/calendars/{entity_id}",
            params={
                "start": window_start.isoformat(),
                "end": window_end.isoformat(),
            },
            headers=headers,
            timeout=timeout,
        )
        response.raise_for_status()
        return response.json() or []

    # Agenda's parallel ophalen: HA heeft er vaak meerdere (iCloud-integraties).
    events_per_calendar: list[tuple[str, list]] = []
    if selected:
        with ThreadPoolExecutor(max_workers=min(8, len(selected))) as executor:
            futures = {
                executor.submit(load_events, entry): entry for entry in selected
            }
            for future in as_completed(futures):
                entity_id, name = futures[future]
                try:
                    events = future.result()
                except Exception as exc:  # noqa: BLE001 - één agenda mag de rest niet stoppen
                    LOGGER.warning("HA-agenda '%s' kon niet worden gelezen: %s", name, exc)
                    continue
                events_per_calendar.append((name, events))

    items: list[AgendaItem] = []
    seen: set[tuple[datetime, datetime, str]] = set()
    for name, events in events_per_calendar:
        for event in events:
            try:
                item = _parse_ha_event(event)
            except Exception as exc:  # noqa: BLE001 - ongeldige afspraak overslaan
                LOGGER.warning("Afspraak in HA-agenda '%s' overgeslagen: %s", name, exc)
                continue
            if item is None or item.end <= now or item.start >= window_end:
                continue
            key = (item.start, item.end, item.summary)
            if key in seen:
                continue
            seen.add(key)
            items.append(item)

    items.sort(key=lambda item: (item.start, 0 if item.all_day else 1, item.end, item.summary))
    return items[:limit]


def fetch_agenda_caldav(
    config: Config, now: datetime | None = None, limit: int = MAX_ITEMS
) -> list[AgendaItem]:
    """Agenda via CalDAV (bijv. iCloud-agenda's van de iPhone)."""
    if not (config.caldav_url and config.caldav_username and config.caldav_password):
        raise RuntimeError(
            "CALDAV_URL, CALDAV_USERNAME of CALDAV_PASSWORD ontbreekt in .env"
        )

    now = (now or datetime.now(CET)).astimezone(CET)
    window_start = datetime.combine(now.date(), time.min, tzinfo=CET)
    window_end = now + timedelta(days=max(1, config.caldav_days_ahead))

    client = caldav.DAVClient(
        url=config.caldav_url,
        username=config.caldav_username,
        password=config.caldav_password,
        timeout=config.caldav_timeout,
    )
    principal = client.principal()
    calendars = principal.calendars()

    wanted = {name.lower() for name in config.caldav_calendars}
    items: list[AgendaItem] = []
    seen: set[tuple[datetime, datetime, str]] = set()

    for calendar in calendars:
        name = str(getattr(calendar, "name", "") or "")
        if wanted and name.lower() not in wanted:
            continue
        try:
            events = calendar.search(
                start=window_start, end=window_end, event=True, expand=True
            )
        except Exception as exc:  # noqa: BLE001 - één kapotte agenda mag de rest niet stoppen
            LOGGER.warning("Agenda '%s' kon niet worden gelezen: %s", name, exc)
            continue

        for event in events:
            try:
                item = _parse_event(event)
            except Exception as exc:  # noqa: BLE001 - ongeldige afspraak overslaan
                LOGGER.warning("Afspraak in agenda '%s' overgeslagen: %s", name, exc)
                continue
            if item is None or item.end <= now or item.start >= window_end:
                continue
            key = (item.start, item.end, item.summary)
            if key in seen:
                continue
            seen.add(key)
            items.append(item)

    items.sort(key=lambda item: (item.start, 0 if item.all_day else 1, item.end, item.summary))
    return items[:limit]
