import argparse
import csv
from dataclasses import fields
from pathlib import Path

from app.application.catalog import CatalogService, parse_game
from app.domain.models import Game
from app.infrastructure.database import Database
from app.settings import database_path


def import_games(catalog: CatalogService, path: Path) -> int:
    games = []
    seen = set()
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file, strict=True)
        expected = {field.name for field in fields(Game)}
        if not reader.fieldnames or len(reader.fieldnames) != len(expected) or set(reader.fieldnames) != expected:
            raise ValueError("Заголовки CSV должны совпадать с заголовками data/games.csv.")
        for row in reader:
            position = reader.line_num
            try:
                if None in row or None in row.values():
                    raise ValueError("Число значений не совпадает с заголовком.")
                game = parse_game(row)
                if game.id in seen:
                    raise ValueError("Повторяется идентификатор игры.")
            except ValueError as error:
                raise ValueError(f"Строка {position}. {error}") from error
            seen.add(game.id)
            games.append(game)
    catalog.import_batch(games)
    return len(games)


def main():
    parser = argparse.ArgumentParser(description="Импорт каталога игр в SQLite")
    parser.add_argument("csv_path", type=Path)
    args = parser.parse_args()
    db = Database(database_path())
    db.initialize()
    try:
        count = import_games(CatalogService(db), args.csv_path)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Ошибка импорта. {error}\n")
    print(f"Импортировано игр: {count}.")


if __name__ == "__main__":
    main()
