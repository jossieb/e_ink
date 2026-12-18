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

Alle frames hebben een zwarte omlijning. Faalt een bron, dan blijft het
dashboard bruikbaar en toont het betreffende frame een nette fallback
(bijv. `Geen bericht van Myra.` of `€ --,--`).

## Bestanden

| Bestand | Functie |
| --- | --- |
| `dashboard.py` | Hoofdscript: bronnen ophalen, renderen, PNG wegschrijven, aflevering verifiëren |
| `config.py` | Leest instellingen en credentials uit `.env` (python-dotenv) |
| `weather.py` | Weer via Weerlive v2 (`liveweer[0]`: `temp`, `samenv`, `image`) |
| `myra.py` | Bericht via `POST /api/verras_me` met Bearer-token (veld `bericht`) |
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

De taak `Myra e-ink dashboard` draait elke 15 minuten met `pythonw.exe`
(geen consolevenster) en logt naar `dashboard.log`:

```bat
schtasks /Query /TN "Myra e-ink dashboard" /FO LIST
schtasks /Run   /TN "Myra e-ink dashboard"
schtasks /Delete /TN "Myra e-ink dashboard" /F
```

Opnieuw aanmaken kan met:

```bat
schtasks /Create /TN "Myra e-ink dashboard" /SC MINUTE /MO 15 /F ^
  /TR "\"C:\Users\jvdhn\Projecten\e_ink\venv\Scripts\pythonw.exe\" \"C:\Users\jvdhn\Projecten\e_ink\dashboard.py\""
```

De taak draait onder de huidige gebruiker zolang die is ingelogd. Het
e-ink scherm haalt de afbeelding nu elk uur op; het dashboard wordt dus
hooguit vier keer per uur vernieuwd tussen twee schermverversingen.

### Raspberry Pi (cron of systemd)

Cron-regel (`crontab -e`):

```cron
*/15 * * * * /home/pi/e_ink/venv/bin/python /home/pi/e_ink/dashboard.py
```

Of gebruik de meegeleverde systemd-units in `deploy/` (pas `User` en paden
aan):

```bash
sudo cp deploy/myra-dashboard.service deploy/myra-dashboard.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now myra-dashboard.timer
systemctl list-timers myra-dashboard.timer
```

## Verhuizen naar een Raspberry Pi

Het script is platformonafhankelijk gemaakt; alleen de omgeving en een paar
`.env`-waarden verschillen:

1. **Kopieer het project** zonder `venv/` (bijv. via git of `scp`) naar
   `/home/pi/e_ink`.
2. **Installeer afhankelijkheden**:
   ```bash
   sudo apt update
   sudo apt install -y python3-venv fonts-dejavu-core
   cd /home/pi/e_ink
   python3 -m venv venv
   . venv/bin/activate
   pip install -r requirements.txt
   ```
   `fonts-dejavu-core` levert `DejaVuSans-Bold.ttf`; `render.py` zoekt naast
   Windows-fonts ook in `/usr/share/fonts/truetype/dejavu` en
   `.../liberation`. Als `pip install` voor Pillow of lxml geen wheel heeft op
   jouw Pi-OS, installeer dan `sudo apt install python3-pil python3-lxml`.
3. **Pas `.env` aan** voor de Pi:
   - `OUTPUT_PATH`: pad naar de geserveerde `static/e_ink/myra.png` op de Pi
     (of een koppeling naar de webserver-map); relatief pad mag ook.
   - `SERVE_URL`: `http://<ip-van-de-webserver>:5050/static/e_ink/myra.png`.
   - `HOME_ASSISTANT_URL`, `MYRA_URL`, `P1_URL`: pas IP-adressen aan als die
     veranderen (Myra en HA draaien op vaste hosts in het LAN).
   - `LOG_FILE=dashboard.log` werkt op beide systemen (relatief aan projectmap).
4. **Testen**: `venv/bin/python dashboard.py --no-publish` en daarna zonder
   `--no-publish`.
5. **Inplannen**: cron-regel of systemd-timer hierboven.

`zoneinfo` gebruikt op de Pi de systeemtijdzone-database (`/usr/share/zoneinfo`,
standaard aanwezig op Raspberry Pi OS). Het script rekent intern altijd in
`Europe/Amsterdam`.

## Uitvoer controleren

De PNG is 800x480 pixels, PIL-mode `1` en PNG-bitdiepte 1 (alleen zwart en
wit). `demo_myra.png` is een voorbeeldweergave van de layout met voorbeelddata.
Het logbestand `dashboard.log` toont per run de tijd, eventuele
bronwaarschuwingen en of de aflevering op `SERVE_URL` is geverifieerd.
