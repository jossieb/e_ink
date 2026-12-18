"""Configuratie voor het e-ink dashboard.

Alle instellingen en authenticaties komen uit een ``.env``-bestand naast dit
script (gelezen met python-dotenv). Zie ``.env.example`` voor de volledige
lijst met variabelen. Zonder ``.env`` start het script met lege credentials;
de dashboard-frames tonen dan een nette fallback in plaats van een crash.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def _resolve_path(raw: str, default: Path | None = None) -> Path:
    """Maakt een pad uit .env platformonafhankelijk.

    ``~`` wordt uitgebreid en een relatief pad wordt ten opzichte van de
    projectmap geplaatst, zodat dezelfde ``.env`` op Windows en Raspberry Pi
    werkt (alleen ``OUTPUT_PATH`` verschilt per machine).
    """
    if not raw:
        return default  # type: ignore[return-value]
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return path


@dataclass(frozen=True)
class Config:
    # Weer (Weerlive)
    weerlive_key: str = ""
    weerlive_locatie: str = "Vlaardingen"
    weerlive_url: str = "https://weerlive.nl/api/weerlive_api_v2.php"

    # Myra (Aura MRM)
    myra_url: str = ""
    myra_token: str = ""
    myra_timeout: int = 45

    # Agenda: bron (auto = Home Assistant als dat is ingesteld, anders CalDAV)
    agenda_source: str = "auto"
    agenda_days_ahead: int = 60

    # Agenda via Home Assistant (calendar-API met long-lived access token)
    home_assistant_url: str = ""
    home_assistant_token: str = ""
    home_assistant_calendars: tuple[str, ...] = ()
    home_assistant_timeout: int = 10

    # Agenda via CalDAV (iCloud)
    caldav_url: str = ""
    caldav_username: str = ""
    caldav_password: str = ""
    caldav_calendars: tuple[str, ...] = ()
    caldav_days_ahead: int = 60
    caldav_timeout: int = 30

    # Stroomprijs (Tibber)
    tibber_url: str = "https://api.tibber.com/v1-beta/gql"
    tibber_token: str = ""
    tibber_timeout: int = 15

    # Verbruik (P1-meter)
    p1_url: str = "http://192.168.178.35/api/v1/data"
    p1_timeout: int = 5

    # Uitvoer
    output_path: Path = BASE_DIR / "myra.png"
    serve_url: str = ""
    log_file: Path | None = None


def load_config() -> Config:
    calendars = tuple(
        part.strip() for part in _env("CALDAV_CALENDARS").split(",") if part.strip()
    )
    ha_calendars = tuple(
        part.strip()
        for part in _env("HOME_ASSISTANT_CALENDARS").split(",")
        if part.strip()
    )
    output_raw = _env("OUTPUT_PATH")
    log_raw = _env("LOG_FILE")
    return Config(
        weerlive_key=_env("WEERLIVE_KEY"),
        weerlive_locatie=_env("WEERLIVE_LOCATIE", "Vlaardingen"),
        weerlive_url=_env(
            "WEERLIVE_URL", "https://weerlive.nl/api/weerlive_api_v2.php"
        ),
        myra_url=_env("MYRA_URL"),
        myra_token=_env("MYRA_TOKEN"),
        myra_timeout=_env_int("MYRA_TIMEOUT", 45),
        agenda_source=_env("AGENDA_SOURCE", "auto").lower(),
        agenda_days_ahead=_env_int("AGENDA_DAYS_AHEAD", 60),
        home_assistant_url=_env("HOME_ASSISTANT_URL"),
        home_assistant_token=_env("HOME_ASSISTANT_TOKEN"),
        home_assistant_calendars=ha_calendars,
        home_assistant_timeout=_env_int("HOME_ASSISTANT_TIMEOUT", 10),
        caldav_url=_env("CALDAV_URL"),
        caldav_username=_env("CALDAV_USERNAME"),
        caldav_password=_env("CALDAV_PASSWORD"),
        caldav_calendars=calendars,
        caldav_days_ahead=_env_int("CALDAV_DAYS_AHEAD", 60),
        caldav_timeout=_env_int("CALDAV_TIMEOUT", 30),
        tibber_url=_env("TIBBER_URL", "https://api.tibber.com/v1-beta/gql"),
        tibber_token=_env("TIBBER_TOKEN"),
        tibber_timeout=_env_int("TIBBER_TIMEOUT", 15),
        p1_url=_env("P1_URL", "http://192.168.178.35/api/v1/data"),
        p1_timeout=_env_int("P1_TIMEOUT", 5),
        output_path=_resolve_path(output_raw, BASE_DIR / "myra.png"),
        serve_url=_env("SERVE_URL"),
        log_file=_resolve_path(log_raw) if log_raw else None,
    )
