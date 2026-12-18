# Myra e-ink dashboard (800x480)

Python-script dat één keer per run een dashboard samenstelt voor een e-ink
display (800x480), er een **puur zwart/wit PNG** (1-bits, geen grijstinten) van
maakt. 

```
+------------------------+----------------------------------------+
| WEER           (1/3)   | MYRA (bericht)                   (2/3) |
| symbool, graden,       |                                        |
| omschrijving           |                                        |
+------------------------+----------------------------------------+
| AGENDA (volle breedte, max. 4 regels)                             |
| datum - dag - tijd - beschrijving item                           |
+------------------------+--------------------+-------------------+
| STROOMPRIJS NU  (1/3)  | GEMIDDELD 4 UUR    | VERBRUIK NU       |
| € per kWh              | € per kWh          | W (P1-meter)      |
+------------------------+--------------------+-------------------+
```

![Alt text](arch_eink.png)

Alle frames hebben een zwarte omlijning. Faalt een bron, dan blijft het
dashboard bruikbaar en toont het betreffende frame een nette fallback
(bijv. `Geen bericht van Myra.` of `€ --,--`).

## Bestanden

| Bestand | Functie |
| --- | --- |
| `dashboard.py` | Hoofdscript: bronnen ophalen, renderen, PNG wegschrijven, aflevering verifiëren |
| `config.py` | Leest instellingen en credentials uit `.env` (python-dotenv) |
| `weather.py` | Weer via Weerlive v2 (`liveweer[0]`: `temp`, `samenv`, `image`) |
| `myra.py` | Dit onderdeel is specifiek voor mijn toepassing, mooie plek om jouw eigen API te implementeren |
| `agenda.py` | Agenda's via Home Assistant (calendar-API) of CalDAV (`import caldav`), recurrences uitgeklapt |
| `energy.py` | Tibber GraphQL (`priceInfo.current` + gemiddelde komende 4 uur) en P1-meter (`active_power_w`) |
| `icons.py` | Zelfgetekende 1-bits weersymbolen (geen externe bestanden) |
| `render.py` | Layout en tekening in PIL mode `"1"` (800x480) |

## Installatie

De virtuele omgeving staat al in `venv/`.

```bat
venv\Scripts\activate
pip install -r requirements.txt
```

## Configuratie (`.env`)

Kopieer `.env.example` naar `.env` en vul de waarden in. `.env` wordt niet in
versiebeheer opgenomen.

| Variabele | Toelichting |
| --- | --- |
| `WEERLIVE_KEY`, `WEERLIVE_LOCATIE` | Weerlive API-key en plaatsnaam. De v2-URL wordt gebruikt; de oude `delen.php`/`json-data-10min.php` endpoints worden uitgefaseerd. |
| `HOME_ASSISTANT_URL`, `HOME_ASSISTANT_TOKEN` | Home Assistant-basis-URL en een long-lived access token. Zodra beide zijn ingesteld, worden de agenda's via de HA calendar-API opgehaald. |
| `HOME_ASSISTANT_CALENDARS` | Optioneel: komma-gescheiden `entity_id`'s of agendanamen (bijv. `calendar.werk, calendar.prive`). Leeg = alle agenda's die HA kent. |
| `AGENDA_SOURCE` | `auto` (standaard: HA als ingesteld, anders CalDAV), `ha` of `caldav`. |
| `CALDAV_URL`, `CALDAV_USERNAME`, `CALDAV_PASSWORD` | Alternatief voor HA: iCloud `https://caldav.icloud.com`, Apple-ID en een **app-specifiek wachtwoord**. |
| `CALDAV_CALENDARS` | Optioneel: komma-gescheiden agendanamen (exact). Leeg = alle agenda's. |
| `TIBBER_TOKEN` | Persoonlijk token van Tibber (`https://developer.tibber.com`). |
| `P1_URL` | HomeWizard P1-meter. |
| `OUTPUT_PATH` | Pad dat de webserver op poort 5050 serveert. Relatief pad = ten opzichte van de projectmap; per machine (Windows/Pi) aanpassen.
| `SERVE_URL` | Controle-URL na wegschrijven (leeg = niet controleren). Pas het IP-adres aan als de server verhuist. |
| `LOG_FILE` | Optioneel logbestand voor geplande runs (roterend, max. 200 kB + 1 backup). Relatief pad = ten opzichte van de projectmap, bijv. `dashboard.log`. |

## Gebruik

```bat
python dashboard.py                 :: ophalen, renderen en afleveren
python dashboard.py --no-publish    :: alleen lokaal opslaan
python dashboard.py --demo          :: voorbeelddata (demo_myra.png), niet publiceren
python dashboard.py --output test.png
python dashboard.py --log-file dashboard.log
```

## Elke 15 minuten draaien

### Windows (Taakplanner, aangemaakt)

De taak `e-ink dashboard` draait elke 15 minuten met `pythonw.exe`
(geen consolevenster) en logt naar `dashboard.log`:

```bat
schtasks /Query /TN "e-ink dashboard" /FO LIST
schtasks /Run   /TN "e-ink dashboard"
schtasks /Delete /TN "e-ink dashboard" /F
```

Opnieuw aanmaken kan met:

```bat
schtasks /Create /TN "e-ink dashboard" /SC MINUTE /MO 15 /F ^
  /TR "\"...\e_ink\venv\Scripts\pythonw.exe\" \"...\e_ink\dashboard.py\""
```

De taak draait onder de huidige gebruiker zolang die is ingelogd. Het
e-ink scherm haalt de afbeelding nu elk uur op; het dashboard wordt dus
hooguit vier keer per uur vernieuwd tussen twee schermverversingen.



