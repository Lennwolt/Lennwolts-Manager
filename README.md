# Lennwolts Manager

Modular Discord management bot foundation using Python, discord.py 2.x and SQLite.

## Implemented in this first version
- Persistent SQLite database
- Slash-command setup
- Welcome and leave messages
- Configurable welcome channel and auto-role
- Persistent verification panel
- Persistent private ticket creation and close controls
- Warning storage and lookup
- Timeout and ban commands
- Basic audit records for bot moderation actions

## Not implemented yet
The requested full team dashboard and rank lifecycle, team notes/history/statistics, voice-support queue and move workflow, transcript export, ticket claiming/ratings/categories, granular per-event audit listeners, configurable embed editor, and a web dashboard are planned for later phases. This repository does not pretend those features are complete.

## Requirements
- Python 3.11+
- Discord application/bot

## Install
1. Create and activate a virtual environment: `python -m venv .venv`
2. Install: `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and set `DISCORD_TOKEN`.
4. In the Discord Developer Portal, enable **Server Members Intent**.
5. Invite with `bot` and `applications.commands` scopes. Grant only the permissions needed: Manage Roles, Manage Channels, Moderate Members, Ban Members, View Channels, Send Messages, Embed Links and Read Message History.
6. Run: `python main.py`

## First setup
Use `/manager_setup`, then `/set_log_channel`, `/set_welcome_channel`, `/set_autorole`, `/verify_panel` and `/set_ticket_config`. Finally post `/ticket_panel`.

## Important
Never paste your bot token into chat or commit it to GitHub. Keep it only in your local `.env` or your host's secret/environment-variable settings. Test in a private server first.

## Automatischer KataBump-Deploy per Pterodactyl API

Der Workflow `.github/workflows/katabump-sync.yml` startet bei jedem Push auf `main`. Er verwendet die Pterodactyl Client API unter `https://control.katabump.com`, lädt neue/geänderte Dateien hoch, entfernt Dateien, die beim letzten Sync vom Repository verwaltet wurden und inzwischen gelöscht sind, und startet anschließend nur den ermittelten Bot-Server neu.

### Einmalige Einrichtung

In GitHub unter **Settings → Secrets and variables → Actions** genau dieses Repository-Secret anlegen:

- `PTERODACTYL_API_TOKEN` – dein Pterodactyl **Client API Key** (persönlicher Key, nicht Application API Key).

Der Workflow ermittelt den Server automatisch über die Serverliste des API-Keys. Aus Sicherheitsgründen muss der Key genau Zugriff auf **einen** Server haben. Wenn mehrere Server erreichbar sind, bricht der Workflow ab, statt versehentlich den falschen Server zu ändern. Der API-Key braucht Dateiverwaltungs- und Power-Rechte (Dateien auflisten/hochladen/schreiben/löschen sowie Neustart).

Die Datei `.env`, SQLite-Datenbanken, Git-Metadaten und der Ordner `.github` werden nicht synchronisiert. Die Datei `.katabump-sync-manifest.json` merkt sich, welche Dateien dieser Workflow verwaltet, damit beim Löschen keine fremden Serverdateien angefasst werden.

**Wichtig:** Den API-Key niemals in den Code oder in einen Commit schreiben. Nur als GitHub Secret speichern. Der Bot muss auf KataBump bereits eingerichtet sein und `main.py` als Python-Startdatei verwenden.



### Erster vollständiger Sync

Das Skript `.github/scripts/katabump_sync.py` ist zugleich der Erst-Sync. Beim allerersten Lauf (wenn noch kein `.katabump-sync-manifest.json` auf dem Server liegt) lädt es alle deploybaren Dateien aus dem Repository hoch. Danach werden nur neue/geänderte Dateien übertragen und zuvor synchronisierte, inzwischen gelöschte Dateien entfernt. Am Ende wird ausschließlich dieser Bot-Server neu gestartet.

Einrichtung: In GitHub unter **Settings → Secrets and variables → Actions** das Secret `PTERODACTYL_API_TOKEN` setzen. Der Key muss genau Zugriff auf einen Server haben und Datei- sowie Power-Rechte besitzen. Optional kann `PTERODACTYL_PANEL_URL` als GitHub Actions Variable gesetzt werden; Standard ist `https://control.katabump.com`.

Aus Sicherheits- und Betriebsgründen werden `.git/`, `.github/`, virtuelle Umgebungen, `.env`, Datenbanken und Python-Cache-Dateien nicht auf den Bot-Server kopiert. Das verhindert unter anderem, dass CI-Konfiguration, geheime Umgebungsdateien oder lokale Laufzeitdaten überschrieben werden.
