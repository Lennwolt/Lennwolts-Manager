#!/usr/bin/env python3
"""
Einmaliger vollständiger KataBump-Upload.

Start:
    python katabump_first_sync.py

Benötigt:
    pip install requests
    PTERODACTYL_API_TOKEN als Umgebungsvariable

Nach einem vollständig erfolgreichen Upload und Neustart löscht sich diese
Datei lokal selbst. Bei einem Fehler bleibt sie zur Fehlersuche erhalten.
"""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath

import requests

PANEL = os.getenv("PTERODACTYL_PANEL_URL", "https://control.katabump.com").rstrip("/")
TOKEN = os.environ.get("PTERODACTYL_API_TOKEN")
if not TOKEN:
    raise SystemExit("Fehler: Umgebungsvariable PTERODACTYL_API_TOKEN fehlt.")

BASE = PANEL + "/api/client"
MANIFEST = ".katabump-sync-manifest.json"
SELF = Path(__file__).resolve()
EXCLUDED_DIRS = {".git", ".github", "__pycache__", ".venv", "venv", ".pytest_cache"}
EXCLUDED_NAMES = {".env", MANIFEST, SELF.name}
EXCLUDED_SUFFIXES = {".sqlite3", ".db", ".pyc"}
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}


def api(method, path, **kwargs):
    response = requests.request(method, BASE + path, headers=HEADERS, timeout=60, **kwargs)
    response.raise_for_status()
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return response.text


def choose_server():
    data = api("GET", "").get("data", [])
    if len(data) != 1:
        labels = [x.get("attributes", {}).get("name", "?") for x in data]
        raise RuntimeError(
            "Der API-Key muss genau Zugriff auf einen Server haben. "
            f"Gefunden: {labels}"
        )
    attrs = data[0]["attributes"]
    return attrs["identifier"], attrs.get("name", "Discord Bot")


def collect_files():
    result = {}
    root = Path.cwd()
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        try:
            if path.resolve() == SELF:
                continue
        except OSError:
            continue
        rel = path.relative_to(root).as_posix()
        parts = PurePosixPath(rel).parts
        if any(part in EXCLUDED_DIRS for part in parts):
            continue
        if path.name in EXCLUDED_NAMES or path.suffix.lower() in EXCLUDED_SUFFIXES:
            continue
        result[rel] = path
    return result


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_remote(server, remote_path):
    try:
        return api("GET", f"/servers/{server}/files/contents",
                   params={"file": "/" + remote_path})
    except requests.HTTPError as error:
        if error.response is not None and error.response.status_code == 404:
            return None
        raise


def create_directories(server, directory):
    current = ""
    for part in PurePosixPath(directory).parts:
        parent = "/" + current if current else "/"
        current = f"{current}/{part}" if current else part
        try:
            api("POST", f"/servers/{server}/files/create-folder",
                json={"root": parent, "name": part})
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code not in (400, 409, 422):
                raise


def upload_file(server, local_path, remote_path):
    parent = str(PurePosixPath(remote_path).parent)
    if parent != ".":
        create_directories(server, parent)
    signed = api("GET", f"/servers/{server}/files/upload",
                 params={"directory": "/" if parent == "." else "/" + parent})
    with local_path.open("rb") as stream:
        response = requests.post(
            signed["attributes"]["url"],
            files={"files": (local_path.name, stream)},
            timeout=180,
        )
        response.raise_for_status()


def delete_files(server, paths):
    by_directory = {}
    for value in paths:
        item = PurePosixPath(value)
        directory = "/" + str(item.parent) if str(item.parent) != "." else "/"
        by_directory.setdefault(directory, []).append(item.name)
    for directory, names in by_directory.items():
        api("POST", f"/servers/{server}/files/delete",
            json={"root": directory, "files": names})


def main():
    server, server_name = choose_server()
    print(f"Zielserver: {server_name} ({server})")
    files = collect_files()
    hashes = {name: sha256(path) for name, path in files.items()}

    old_manifest = read_remote(server, MANIFEST)
    if old_manifest is None:
        previous = {}
        print("Erster Lauf: kompletter Datei-Upload.")
    else:
        previous = json.loads(old_manifest)
        if isinstance(previous, list):
            previous = {name: None for name in previous}

    deleted = sorted(set(previous) - set(files))
    if deleted:
        print(f"Entferne {len(deleted)} zuvor synchronisierte Datei(en).")
        delete_files(server, deleted)

    changed = [
        name for name, checksum in hashes.items()
        if previous.get(name) != checksum
    ]
    for index, name in enumerate(changed, start=1):
        print(f"[{index}/{len(changed)}] {name}")
        upload_file(server, files[name], name)

    # Manifest erst nach erfolgreichem Datei-Transfer aktualisieren.
    manifest_response = requests.post(
        BASE + f"/servers/{server}/files/write",
        headers={**HEADERS, "Content-Type": "text/plain"},
        params={"file": "/" + MANIFEST},
        data=json.dumps(hashes, indent=2, sort_keys=True).encode("utf-8"),
        timeout=60,
    )
    manifest_response.raise_for_status()

    api("POST", f"/servers/{server}/power", json={"signal": "restart"})
    print(f"Fertig: {len(changed)} Datei(en) übertragen, {len(deleted)} entfernt.")
    print("Bot-Server wurde neu gestartet.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Sync fehlgeschlagen: {error}")
        raise
    else:
        # Nur bei vollständig erfolgreichem Sync löschen. Bei Fehlern bleibt
        # das Skript erhalten, damit der Fehler behoben und erneut gestartet
        # werden kann.
        try:
            SELF.unlink()
            print("Einmaliges Sync-Skript wurde lokal gelöscht.")
        except OSError as error:
            print(f"Sync erfolgreich, Skript konnte aber nicht gelöscht werden: {error}")
