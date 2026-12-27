#!/usr/bin/env python3
"""Mirror tracked project files to one Pterodactyl/KataBump server."""
import json
import os
from pathlib import Path, PurePosixPath
from urllib.parse import quote

import requests

PANEL = "https://control.katabump.com"
TOKEN = os.environ["PTERODACTYL_API_TOKEN"]
BASE = PANEL + "/api/client"
MANIFEST = ".katabump-sync-manifest.json"
EXCLUDED_DIRS = {".git", ".github", "__pycache__", ".venv", "venv"}
EXCLUDED_NAMES = {".env", MANIFEST}
EXCLUDED_SUFFIXES = {".sqlite3", ".db", ".pyc"}
HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/json",
}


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
        names = [item["attributes"].get("name", "?") for item in servers]
        raise RuntimeError(
            "Der API-Key muss genau einen erreichbaren Server haben, damit sicher "
            f"automatisch synchronisiert werden kann. Gefunden: {names}"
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
        if path.name in EXCLUDED_NAMES or path.suffix in EXCLUDED_SUFFIXES:
            continue
        files[rel] = path
    return files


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
            # Existing directories are expected; other errors should not be hidden.
            if exc.response is None or exc.response.status_code not in (400, 409, 422):
                raise


def upload(server, local_path, remote_path):
    directory = str(PurePosixPath(remote_path).parent)
    if directory != ".":
        ensure_dirs(server, directory)
    signed = api("GET", f"/servers/{server}/files/upload",
                 params={"directory": "/" if directory == "." else "/" + directory})
    url = signed["attributes"]["url"]
    with open(local_path, "rb") as stream:
        response = requests.post(url, files={"files": (Path(local_path).name, stream)},
                                 timeout=180)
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
    print(f"Synchronisiere KataBump-Server: {name} ({server})")
    current = local_files()
    previous_raw = remote_read(server, MANIFEST)
    previous = set(json.loads(previous_raw)) if previous_raw else set()
    stale = sorted(previous - set(current))
    if stale:
        print("Entferne:", ", ".join(stale))
        delete_remote(server, stale)

    for rel, path in sorted(current.items()):
        print("Upload:", rel)
        upload(server, str(path), rel)

    remote_write(server, MANIFEST, json.dumps(sorted(current), indent=2))
    api("POST", f"/servers/{server}/power", json={"signal": "restart"})
    print("Dateien synchronisiert; Bot-Server wurde neu gestartet.")


if __name__ == "__main__":
    main()
