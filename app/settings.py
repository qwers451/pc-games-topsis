from os import getenv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def database_path() -> Path:
    return Path(getenv("GAME_PICK_DB", ROOT / "var" / "games.sqlite3"))
