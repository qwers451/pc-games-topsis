from dataclasses import dataclass, field


@dataclass(frozen=True)
class Criterion:
    key: str
    label: str
    maximize: bool


CRITERIA = (
    Criterion("price", "Низкая цена", False),
    Criterion("disk", "Мало места на диске", False),
    Criterion("ram", "Мало оперативной памяти", False),
    Criterion("reviews", "Положительные отзывы", True),
    Criterion("genres", "Любимые жанры", True),
    Criterion("coop", "Кооператив", True),
    Criterion("russian", "Русский интерфейс", True),
    Criterion("hours", "Близкая длительность", False),
)

GENRES = ("Головоломка", "Приключение", "Платформер", "Ролевая", "Симулятор",
          "Стратегия", "Шутер", "Экшен")
DEFAULT_WEIGHTS = dict(zip((criterion.key for criterion in CRITERIA), (2, 1, 1, 3, 0, 1, 1, 0)))


@dataclass(frozen=True)
class Game:
    id: int
    title: str
    description: str
    genres: tuple[str, ...]
    price: float
    disk_gb: float
    ram_gb: float
    review_percent: float
    coop: bool
    russian: bool
    hours: float
    store_url: str
    duration_url: str
    snapshot_date: str


@dataclass(frozen=True)
class Preferences:
    budget: float | None = None
    ram_gb: float | None = None
    disk_gb: float | None = None
    desired_hours: float | None = None
    genres: tuple[str, ...] = ()
    weights: dict[str, int] = field(default_factory=lambda: DEFAULT_WEIGHTS.copy())

    def accepts(self, game: Game) -> bool:
        limits = ((game.price, self.budget), (game.ram_gb, self.ram_gb), (game.disk_gb, self.disk_gb))
        return all(limit is None or value <= limit for value, limit in limits)

    def effective_weights(self) -> dict[str, int]:
        weights = {criterion.key: self.weights.get(criterion.key, 0) for criterion in CRITERIA}
        if any(type(weight) is not int or not 0 <= weight <= 5 for weight in weights.values()):
            raise ValueError("Вес должен быть целым числом от 0 до 5.")
        if not self.genres:
            weights["genres"] = 0
        if self.desired_hours is None:
            weights["hours"] = 0
        if not any(weights.values()):
            raise ValueError("Укажите положительный вес хотя бы для одного доступного критерия.")
        return weights


@dataclass(frozen=True)
class RankedGame:
    game: Game
    values: dict[str, float]
    distance_best: float
    distance_worst: float
    score: float


@dataclass(frozen=True)
class User:
    id: int
    email: str
    is_admin: bool


@dataclass(frozen=True)
class Session:
    token: str
    csrf: str
    user_id: int | None
    expires_at: int
