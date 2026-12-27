import logging
import os

from dotenv import load_dotenv

from manager.bot import LennwoltsManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)


def main() -> None:
    load_dotenv()
    token = os.getenv("DISCORD_TOKEN")
    if not token or token == "put_your_token_here":
        raise RuntimeError(
            "DISCORD_TOKEN fehlt. Lege lokal eine .env-Datei an; "
            "lade sie niemals zu GitHub hoch."
        )
    LennwoltsManager().run(token, log_handler=None)


if __name__ == "__main__":
    main()
