"""Bericht van Myra ophalen via Aura MRM.

Endpoint (zie ``aura_mrm/app.py``):

    POST {MYRA_URL}/api/verras_me
    Authorization: Bearer <MYRA_TOKEN>
    Content-Type: application/json
    Body: {"bron": "e_ink"}   (optioneel)

De respons is JSON met onder andere ``ok``, ``uitgevoerd``, ``status`` en
``bericht``: de door Myra samengestelde boodschap.
"""
from __future__ import annotations

import logging
import re

import requests

from config import Config

LOGGER = logging.getLogger(__name__)

# Emoji en pictogrammen die in een 1-bits e-ink font niet renderen.
_EMOJI_RE = re.compile(
    "["
    "\U0001F000-\U0001FAFF"  # emoji-blokken
    "\U0001F1E6-\U0001F1FF"  # vlaggen
    "\U00002600-\U000027BF"  # symbolen / dingbats
    "\U00002B00-\U00002BFF"  # pijlen en sterren
    "\U0000FE0F"             # variatie-selector
    "\U0000200D"             # zero-width joiner
    "]"
)
_TAG_RE = re.compile(r"<[^>]+>")

# Operationele statusregels die Myra achter een dashboardbericht plakt
# (zie aura_mrm/myra_agent/groups/actions.py, action_myra_says / _message_write):
#   "Bericht op het dashboard gezet. Bron: spreukenlijst (context_data.json)."
#   "Ik kon het niet op het dashboard zetten: ..."
_STATUS_PREFIXES = (
    "bericht op het dashboard gezet",
    "bericht op dashboard gezet",
    "ik kon het niet op het dashboard zetten",
    "bron:",
)


def _is_status_line(line: str, after_status: bool) -> bool:
    lowered = line.strip().lower()
    if not lowered:
        return False
    if lowered.startswith(_STATUS_PREFIXES[:3]):
        return True
    # Een losse "Bron: ..."-regel hoort bij de voorafgaande statusregel.
    return after_status and lowered.startswith("bron:")


def clean_message(text: str) -> str:
    """Maakt een Myra-bericht geschikt voor 1-bits weergave.

    HTML-tags en emoji worden verwijderd, markdown-accenten (``**``) gestript
    en witruimte wordt genormaliseerd. Operationele statusregels zoals
    "Bericht op het dashboard gezet. Bron: ..." worden verwijderd, zodat op het
    e-ink dashboard alleen het eigenlijke bericht staat.
    """
    text = _TAG_RE.sub(" ", str(text or ""))
    text = _EMOJI_RE.sub("", text)
    text = text.replace("**", "").replace("__", "")
    text = "".join(char for char in text if ord(char) <= 0xFFFF)

    kept_lines: list[str] = []
    after_status = False
    for raw_line in text.splitlines():
        line = " ".join(raw_line.split())
        if not line:
            after_status = False
            continue
        if _is_status_line(line, after_status):
            after_status = True
            continue
        after_status = False
        kept_lines.append(line)
    return "\n".join(kept_lines).strip()


def fetch_myra_message(config: Config) -> str:
    if not config.myra_url or not config.myra_token:
        raise RuntimeError("MYRA_URL of MYRA_TOKEN ontbreekt in .env")

    url = config.myra_url.rstrip("/") + "/api/verras_me"
    response = requests.post(
        url,
        json={"bron": "e_ink"},
        headers={
            "Authorization": f"Bearer {config.myra_token}",
            "Content-Type": "application/json",
        },
        timeout=config.myra_timeout,
    )
    response.raise_for_status()
    payload = response.json()

    if not payload.get("ok"):
        status = payload.get("status") or "onbekend"
        error = payload.get("error") or ""
        raise RuntimeError(f"Myra gaf status '{status}' terug: {error}".strip())

    message = clean_message(payload.get("bericht") or "")
    if not message:
        raise RuntimeError("Myra gaf een leeg bericht terug")
    return message
