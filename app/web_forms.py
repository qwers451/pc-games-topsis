from app.application.catalog import money, number
from app.domain.models import CRITERIA, GENRES, Preferences


def profile_values(preferences):
    return {
        "budget": preferences.budget,
        "ram_gb": preferences.ram_gb,
        "disk_gb": preferences.disk_gb,
        "desired_hours": preferences.desired_hours,
        "genres": preferences.genres,
        **{f"weight_{key}": weight for key, weight in preferences.weights.items()},
    }


def parse_profile(form):
    genres = tuple(dict.fromkeys(form.getlist("genres")))
    if not set(genres).issubset(GENRES):
        raise ValueError("Выберите жанры из списка.")
    try:
        weights = {criterion.key: int(form.get(f"weight_{criterion.key}", "0")) for criterion in CRITERIA}
    except ValueError:
        raise ValueError("Вес должен быть целым числом от 0 до 5.") from None
    prefs = Preferences(
        budget=money(form.get("budget", ""), "Бюджет", optional=True),
        ram_gb=number(form.get("ram_gb", ""), "Оперативная память", 1024, optional=True),
        disk_gb=number(form.get("disk_gb", ""), "Свободное место", 10_000, optional=True),
        desired_hours=number(form.get("desired_hours", ""), "Длительность", 5000,
                             optional=True, minimum=0.01),
        genres=genres,
        weights=weights,
    )
    prefs.effective_weights()
    return prefs


def parse_filters(query):
    genre = query.get("genre", "")
    if genre and genre not in GENRES:
        raise ValueError("Выберите жанр из списка.")
    return {
        "genre": genre,
        "coop": query.get("coop") == "1",
        "russian": query.get("russian") == "1",
        "max_price": money(query.get("max_price", ""), "Цена", optional=True),
    }


def visible(value):
    return "" if value is None else value


def decimal(value, digits=None):
    if digits is None:
        return f"{value:g}".replace(".", ",")
    return f"{value:.{digits}f}".replace(".", ",")
