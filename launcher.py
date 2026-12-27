#!/usr/bin/env python3
"""Pull the latest public GitHub version, then start the Discord bot.

Configure KataBump's Python file/start file as: launcher.py
The repository must first be cloned into the server's /home/container directory.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def run(command):
    subprocess.run(command, cwd=ROOT, check=True)

def main():
    if not (ROOT / ".git").is_dir():
        raise SystemExit(
            "Git-Repository fehlt. Klone zuerst "
            "https://github.com/Lennwolt/Lennwolts-Manager.git "
            "in /home/container."
        )

    print("Hole die neueste Version von GitHub ...", flush=True)
    run(["git", "pull", "--ff-only", "origin", "main"])

    print("Starte Lennwolts Manager ...", flush=True)
    run([sys.executable, "main.py"])

if __name__ == "__main__":
    main()
