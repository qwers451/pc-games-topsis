from datetime import date
from decimal import Decimal, InvalidOperation
from math import isfinite
from urllib.parse import urlsplit

from app.domain.models import GENRES, Game


def number(value, label, maximum, *, optional=False, minimum=0):
    raw = str(value).strip().replace(",", ".")
    if not raw and optional:
        return None
    try:
        result = float(raw)
    except ValueError:
        raise ValueError(f"{label}. Введите число.") from None
    if not isfinite(result) or not minimum <= result <= maximum:
        raise ValueError(f"{label}. Допустимый диапазон от {minimum} до {maximum}.")
    return result


def money(value, label, *, optional=False):
    raw = str(value).strip().replace(",", ".")
    if not raw and optional:
        return None
    if "_" in raw:
        raise ValueError(f"{label}. Введите число без подчёркиваний.")
    try:
        result = Decimal(raw)
    except InvalidOperation:
        raise ValueError(f"{label}. Введите число.") from None
    if not result.is_finite() or not 0 <= result <= 10_000:
        raise ValueError(f"{label}. Допустимый диапазон от 0 до 10000.")
    # Проверяем центы до перехода к float, чтобы очень малая дробь не стала нулём.
    if result != result.quantize(Decimal("0.01")):
        raise ValueError(f"{label}. Укажите сумму с точностью до цента.")
    return float(result)


def required_text(value, label, max_length):
    result = str(value).strip()
    if not result or len(result) > max_length:
        raise ValueError(f"{label}. Допустимо от 1 до {max_length} символов.")
    return result


def public_url(value, label):
    result = required_text(value, label, 500)
    parts = urlsplit(result)
    if parts.scheme != "https" or not parts.hostname or parts.username or any(c.isspace() for c in result):
        raise ValueError(f"{label}. Укажите ссылку HTTPS.")
    return result


def parse_flag(value):
    flag = str(value).strip().lower()
    if flag in {"1", "true", "on"}:
        return True
    if flag in {"0", "false", "off"}:
        return False
    raise ValueError("Для признака укажите 1 (да) или 0 (нет).")


def parse_game(data) -> Game:
    try:
        game_id = int(data.get("id", ""))
        if not 1 <= game_id <= 2_147_483_647:
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError("Идентификатор игры должен быть целым положительным числом.") from None
    genres = tuple(dict.fromkeys(part.strip() for part in str(data.get("genres", "")).split("|")))
    if not set(genres).issubset(GENRES):
        raise ValueError("Выберите хотя бы один жанр из списка.")
    try:
        snapshot_date = date.fromisoformat(str(data.get("snapshot_date", ""))).isoformat()
    except ValueError:
        raise ValueError("Укажите дату данных в формате ГГГГ-ММ-ДД.") from None
    return Game(
        id=game_id,
        title=required_text(data.get("title", ""), "Название", 120),
        description=required_text(data.get("description", ""), "Описание", 1800),
        genres=genres,
        price=money(data.get("price", ""), "Цена в USD"),
        disk_gb=number(data.get("disk_gb", ""), "Место на диске в ГБ", 10_000, minimum=0.01),
        ram_gb=number(data.get("ram_gb", ""), "ОЗУ в ГБ", 1024, minimum=0.01),
        review_percent=number(data.get("review_percent", ""), "Положительные отзывы в процентах", 100),
        coop=parse_flag(data.get("coop", "")),
        russian=parse_flag(data.get("russian", "")),
        hours=number(data.get("hours", ""), "Часы основной кампании", 5000, minimum=0.01),
        store_url=public_url(data.get("store_url", ""), "Страница Steam"),
        duration_url=public_url(data.get("duration_url", ""), "Источник длительности"),
        snapshot_date=snapshot_date,
    )


class CatalogService:
    def __init__(self, database):
        self.database = database

    def list_games(self) -> list[Game]:
        with self.database.transaction() as work:
            return work.games.list()

    def game(self, game_id: int) -> Game | None:
        with self.database.transaction() as work:
            return work.games.get(game_id)

    def save(self, game: Game, *, editing: bool) -> None:
        with self.database.transaction() as work:
            if editing:
                # Один UPDATE не восстановит игру, удалённую другим запросом.
                if not work.games.update(game):
                    raise LookupError("Игра не найдена.")
            else:
                work.games.save(game, replace=False)

    def import_batch(self, games: list[Game]) -> None:
        with self.database.transaction() as work:
            for game in games:
                work.games.save(game)

    def delete(self, game_id: int) -> bool:
        with self.database.transaction() as work:
            return work.games.delete(game_id)
