from decimal import Decimal
from math import dist, hypot

from app.domain.models import CRITERIA, Game, Preferences, RankedGame


def criterion_values(game: Game, preferences: Preferences) -> dict[str, float]:
    preferred_genres = set(preferences.genres)
    genre_share = 0.0
    if preferred_genres:
        genre_share = len(preferred_genres.intersection(game.genres)) / len(preferred_genres)
    duration_gap = 0.0
    if preferences.desired_hours is not None:
        # Вычитаем десятичные часы точно, чтобы равные отклонения остались равными.
        game_hours = Decimal(str(game.hours))
        desired_hours = Decimal(str(preferences.desired_hours))
        duration_gap = float(abs(game_hours - desired_hours))
    return {
        "price": game.price,
        "disk": game.disk_gb,
        "ram": game.ram_gb,
        "reviews": game.review_percent,
        "genres": genre_share,
        "coop": float(game.coop),
        "russian": float(game.russian),
        "hours": duration_gap,
    }


def rank_games(games: list[Game], preferences: Preferences) -> list[RankedGame]:
    weights = preferences.effective_weights()
    if not games:
        return []

    criteria = [criterion for criterion in CRITERIA if weights[criterion.key] > 0]
    values = [criterion_values(game, preferences) for game in games]
    total_weight = sum(weights.values())
    columns = []
    best = []
    worst = []

    for criterion in criteria:
        key = criterion.key
        column = [row[key] for row in values]
        # Делим значения на евклидову норму столбца, затем применяем вес.
        # Нулевой столбец не различает игры, поэтому оставляем его нулевым.
        norm = hypot(*column)
        weight = weights[key] / total_weight
        weighted = [value / norm * weight if norm else 0.0 for value in column]
        columns.append(weighted)
        low, high = min(weighted), max(weighted)
        best.append(high if criterion.maximize else low)
        worst.append(low if criterion.maximize else high)

    ranking = []
    for game, raw_values, row in zip(games, values, zip(*columns)):
        distance_best = dist(row, best)
        distance_worst = dist(row, worst)
        total_distance = distance_best + distance_worst
        # Единственная игра занимает первое место, равные варианты делят результат.
        score = 1.0 if len(games) == 1 else 0.5
        if total_distance:
            score = distance_worst / total_distance
        ranking.append(RankedGame(game, raw_values, distance_best, distance_worst, score))
    return sorted(ranking, key=lambda row: (-row.score, row.game.title.casefold(), row.game.id))
