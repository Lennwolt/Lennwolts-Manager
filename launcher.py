#!/usr/bin/env python3
"""Start the bot and check GitHub for new commits every five minutes.

Configure KataBump's Python start file as: launcher.py
The repository must first be cloned into /home/container.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHECK_INTERVAL = 5 * 60
POLL_INTERVAL = 5


def run(command):
    return subprocess.run(
        command,
        cwd=ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


def stop_bot(process):
    if process.poll() is not None:
        return
    print("Beende den Bot für das Update ...", flush=True)
    process.terminate()
    try:
        process.wait(timeout=20)
    except subprocess.TimeoutExpired:
        print("Bot reagiert nicht; Prozess wird beendet.", flush=True)
        process.kill()
        process.wait()


def start_bot():
    print("Starte Lennwolts Manager ...", flush=True)
    return subprocess.Popen([sys.executable, "main.py"], cwd=ROOT)


def main():
    if not (ROOT / ".git").is_dir():
        raise SystemExit(
            "Git-Repository fehlt. Klone zuerst "
            "https://github.com/Lennwolt/Lennwolts-Manager.git "
            "in /home/container."
        )

    print("Hole die neueste Version von GitHub ...", flush=True)
    run(["git", "pull", "--ff-only", "origin", "main"])

    bot = start_bot()
    next_check = time.monotonic() + CHECK_INTERVAL

    try:
        while True:
            time.sleep(POLL_INTERVAL)

            # Bei einem regulären Bot-Ende auch den Launcher beenden.
            if bot.poll() is not None:
                print(
                    f"Der Bot wurde beendet (Exit-Code {bot.returncode}).",
                    flush=True,
                )
                return bot.returncode or 0

            if time.monotonic() < next_check:
                continue

            next_check = time.monotonic() + CHECK_INTERVAL
            print("Prüfe GitHub auf neue Commits ...", flush=True)

            try:
                fetch = run(["git", "fetch", "origin", "main"])
                local_commit = run(["git", "rev-parse", "HEAD"]).stdout.strip()
                remote_commit = run(
                    ["git", "rev-parse", "origin/main"]
                ).stdout.strip()
            except (subprocess.CalledProcessError, OSError) as error:
                print(f"Git-Prüfung fehlgeschlagen: {error}", flush=True)
                continue

            if local_commit == remote_commit:
                print("Keine neuen Commits gefunden.", flush=True)
                continue

            print("Neuer Commit gefunden. Aktualisiere den Bot ...", flush=True)
            stop_bot(bot)

            try:
                pull = run(["git", "pull", "--ff-only", "origin", "main"])
                if pull.stdout:
                    print(pull.stdout, end="", flush=True)
            except (subprocess.CalledProcessError, OSError) as error:
                print(
                    f"Update fehlgeschlagen: {error}. "
                    "Der Bot wird mit dem vorhandenen Stand neu gestartet.",
                    flush=True,
                )
                bot = start_bot()
                next_check = time.monotonic() + CHECK_INTERVAL
                continue

            # Auch Änderungen an launcher.py selbst übernehmen.
            print("Starte den aktualisierten Launcher neu ...", flush=True)
            os.execv(sys.executable, [sys.executable, str(ROOT / "launcher.py")])

    except KeyboardInterrupt:
        print("Launcher wird beendet ...", flush=True)
        stop_bot(bot)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
