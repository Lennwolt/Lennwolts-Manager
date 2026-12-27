# Lennwolts Manager

Modular Discord management bot foundation using Python, discord.py 2.x and SQLite.

## Implemented in this first version
- Persistent SQLite database
- Slash-command setup
- Welcome and leave messages
- Configurable welcome channel and auto-role
- Persistent verification panel
- Persistent private ticket creation and close controls\n- Interactive `/ticket_setup` with up to 20 custom categories, emojis, descriptions and per-category welcome messages\n- Customizable ticket-panel message and green publish button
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

## KataBump: öffentliches GitHub-Repository automatisch beim Start aktualisieren

Das Repository ist öffentlich. KataBump kann es deshalb per HTTPS ohne GitHub-Token klonen und aktualisieren. Es wird kein Pterodactyl-/KataBump-API-Key benötigt und kein Hosting-Token in GitHub Actions gespeichert.

### Einmalige Einrichtung auf KataBump
1. Öffne die Server-Konsole und stelle sicher, dass das Projektverzeichnis leer ist.
2. Klone das Repository im Projektverzeichnis (normalerweise `/home/container`):
   ```bash
   git clone https://github.com/Lennwolt/Lennwolts-Manager.git .
   ```
3. Stelle im Tab **Startup** die Python-Startdatei auf `launcher.py`.
4. Hinterlege deinen Discord-Bot-Token weiterhin ausschließlich als Umgebungsvariable auf KataBump (z. B. `DISCORD_TOKEN`). Der Discord-Token gehört nicht auf GitHub.
5. Starte den Server.

Bei jedem Start führt `launcher.py` zuerst `git pull --ff-only origin main` aus und startet danach `main.py`. KataBump installiert die Pakete aus `requirements.txt` gemäß seiner Python-Abhängigkeitsverwaltung.

### Wann werden Änderungen übernommen?
Ein Push nach GitHub wird beim nächsten Start/Neustart des KataBump-Servers abgerufen. Ein laufender Bot wird durch einen GitHub-Push allein nicht sofort neu gestartet. Dafür wäre eine von KataBump unterstützte GitHub-Auto-Deploy/Webhook-Funktion oder eine authentifizierte Neustart-Schnittstelle nötig. Der hier eingerichtete Git-Pull benötigt aber keinen GitHub-Token, solange das Repository öffentlich bleibt.

Wenn du das Repository später auf privat stellst, funktioniert der anonyme Clone/Pull nicht mehr; dann ist eine Authentifizierung für Git erforderlich.

## Important
Never paste your bot token into chat or commit it to GitHub. Keep it only in KataBump's environment-variable settings or a local `.env` file that is excluded from Git. Test in a private Discord server first.
