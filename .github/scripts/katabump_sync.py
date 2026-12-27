#!/usr/bin/env python3
"""Initial and incremental mirror of repository files to one Pterodactyl server.

First run: uploads every deployable repository file.
Later runs: uploads new/changed files, removes previously managed deleted files,
then restarts only the selected server.
"""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath

import requests

PANEL = os.getenv("PTERODACTYL_PANEL_URL", "https://control.katabump.com").rstrip("/")
TOKEN = os.environ["PTERODACTYL_API_TOKEN"]
BASE = PANEL + "/api/client"
MANIFEST = ".katabump-sync-manifest.json"

# Repository metadata, CI files, local environments and runtime data must stay
# off the bot host. All other tracked/untracked project files are mirrored.
EXCLUDED_DIRS = {".git", ".github", "__pycache__", ".venv", "venv", ".pytest_cache"}
EXCLUDED_NAMES = {".env", MANIFEST}
EXCLUDED_SUFFIXES = {".sqlite3", ".db", ".pyc"}
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}


def api(method, path, **kwargs):
    response = requests.request(method, BASE + path, headers=HEADERS, timeout=60, **kwargs)
    response.raise_for_status()
    if response.content:
        try:
            return response.json()
        except ValueError:
            return response.text
    return None


def get_server():
    result = api("GET", "")
    servers = result.get("data", [])
    if len(servers) != 1:
        names = [item.get("attributes", {}).get("name", "?") for item in servers]
        raise RuntimeError(
            "Der API-Key muss genau Zugriff auf einen Server haben. "
            f"Gefunden: {names}"
        )
    attrs = servers[0]["attributes"]
    return attrs["identifier"], attrs.get("name", "Discord Bot")


def local_files():
    files = {}
    for path in Path(".").rglob("*"):
        if not path.is_file():
            continue
        rel = path.as_posix()
        parts = PurePosixPath(rel).parts
        if any(part in EXCLUDED_DIRS for part in parts):
            continue
        if path.name in EXCLUDED_NAMES or path.suffix.lower() in EXCLUDED_SUFFIXES:
            continue
        files[rel] = path
    return files


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def remote_read(server, file_path):
    try:
        return api("GET", f"/servers/{server}/files/contents",
                   params={"file": "/" + file_path})
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 404:
            return None
        raise


def remote_write(server, file_path, content):
    response = requests.post(
        BASE + f"/servers/{server}/files/write",
        headers={**HEADERS, "Content-Type": "text/plain"},
        params={"file": "/" + file_path},
        data=content.encode("utf-8"),
        timeout=60,
    )
    response.raise_for_status()


def ensure_dirs(server, directory):
    current = ""
    for part in PurePosixPath(directory).parts:
        parent = "/" + current if current else "/"
        current = f"{current}/{part}" if current else part
        try:
            api("POST", f"/servers/{server}/files/create-folder",
                json={"root": parent, "name": part})
        except requests.HTTPError as exc:
            # Pterodactyl returns a client error if the directory already exists.
            if exc.response is None or exc.response.status_code not in (400, 409, 422):
                raise


def upload(server, local_path, remote_path):
    directory = str(PurePosixPath(remote_path).parent)
    if directory != ".":
        ensure_dirs(server, directory)
    signed = api(
        "GET", f"/servers/{server}/files/upload",
        params={"directory": "/" if directory == "." else "/" + directory},
    )
    with local_path.open("rb") as stream:
        response = requests.post(
            signed["attributes"]["url"],
            files={"files": (local_path.name, stream)},
            timeout=180,
        )
        response.raise_for_status()


def delete_remote(server, stale):
    grouped = {}
    for path in stale:
        p = PurePosixPath(path)
        root = "/" + str(p.parent) if str(p.parent) != "." else "/"
        grouped.setdefault(root, []).append(p.name)
    for root, names in grouped.items():
        api("POST", f"/servers/{server}/files/delete",
            json={"root": root, "files": names})


def main():
    server, name = get_server()
    print(f"Synchronisiere Server: {name} ({server})")
    current = local_files()
    current_hashes = {rel: digest(path) for rel, path in current.items()}

    raw_manifest = remote_read(server, MANIFEST)
    first_run = raw_manifest is None
    if first_run:
        previous = {}
        print("Erster Lauf erkannt: Der vollständige deploybare Repository-Inhalt wird übertragen.")
    else:
        previous = json.loads(raw_manifest)
        # Backwards compatibility with the earlier manifest format (a list of paths).
        if isinstance(previous, list):
            previous = {path: None for path in previous}

    stale = sorted(set(previous) - set(current))
    if stale:
        print("Entferne gelöschte, zuvor verwaltete Dateien:", ", ".join(stale))
        delete_remote(server, stale)

    changed = [
        rel for rel, file_hash in current_hashes.items()
        if first_run or previous.get(rel) != file_hash
    ]
    for rel in changed:
        print(("Erst-Upload: " if first_run else "Upload/Update: ") + rel)
        upload(server, current[rel], rel)

    remote_write(server, MANIFEST, json.dumps(current_hashes, indent=2, sort_keys=True))
    api("POST", f"/servers/{server}/power", json={"signal": "restart"})
    print(f"Sync abgeschlossen: {len(changed)} Dateien übertragen, {len(stale)} entfernt.")
    print("Nur der ausgewählte Bot-Server wurde neu gestartet.")


if __name__ == "__main__":
    main()
