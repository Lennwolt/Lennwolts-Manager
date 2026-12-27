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
## Automatischer KataBump-Deploy

Der Workflow `.github/workflows/katabump-sync.yml` läuft bei jedem Push auf `main`. Er synchronisiert den Repository-Inhalt nach `/home/container`: neue Dateien werden hochgeladen, geänderte überschrieben und entfernte Repository-Dateien auf dem Server gelöscht. Danach wird nur der in den Secrets konfigurierte KataBump-Server (dein Bot-Server) neu gestartet.

`.env`, SQLite-Datenbanken (`*.sqlite3` / `*.db`), Git-Metadaten und `.github` werden beim Spiegeln ausgeschlossen, damit Zugangsdaten und Bot-Datenbank erhalten bleiben.

### Einmalige Einrichtung

Lege in GitHub unter **Settings → Secrets and variables → Actions** diese Repository-Secrets an:

| Secret | Inhalt |
|---|---|
| `KATABUMP_SFTP_HOST` | SFTP-Hostname aus KataBump → Settings (ohne `sftp://`) |
| `KATABUMP_SFTP_PORT` | SFTP-Port (laut KataBump-FAQ normalerweise `2022`) |
| `KATABUMP_SFTP_USER` | Server-ID / SFTP-Benutzername |
| `KATABUMP_SFTP_PASSWORD` | SFTP-Passwort |
| `KATABUMP_PANEL_URL` | Panel-Adresse, z. B. `https://control.katabump.com` |
| `KATABUMP_API_TOKEN` | Client-API-Token des Panels |
| `KATABUMP_SERVER_ID` | Server-Identifier aus der Server-URL |

Der API-Token muss die Power-Aktion für genau diesen Server erlauben. Der Neustart nutzt die Pterodactyl-kompatible Client-API. Ob KataBump für dein Konto Client-API-Tokens freigibt, ist in den öffentlich verfügbaren KataBump-Anleitungen nicht bestätigt; falls nicht, muss der Neustart-Aufruf angepasst werden.

**Sicherheit:** Discord-Token und Zugangsdaten niemals committen, sondern nur als GitHub Secrets speichern. KataBump muss bereits eingerichtet sein und `main.py` muss als Python-Startdatei konfiguriert sein.
