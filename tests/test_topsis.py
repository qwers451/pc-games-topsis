import pytest

from app.domain.models import CRITERIA, Game, Preferences
from app.domain.topsis import rank_games


def game(game_id, title, price=10, reviews=60, **fields):
    defaults = {
        "description": "Описание игры", "genres": ("Головоломка",),
        "price": price, "disk_gb": 10, "ram_gb": 4,
        "review_percent": reviews, "coop": False, "russian": True,
        "hours": 10, "store_url": "https://example.com/store",
        "duration_url": "https://example.com/duration", "snapshot_date": "2026-01-01",
    }
    return Game(id=game_id, title=title, **(defaults | fields))


def test_weights_change_winner_and_match_hand_calculation():
    games = [game(1, "A"), game(2, "B", 20, 90)]
    result = rank_games(games, Preferences(weights={"price": 3, "reviews": 1}))
    assert [row.game.id for row in result] == [1, 2]
    assert [row.score for row in result] == pytest.approx([0.828689, 0.171311], abs=1e-5)
    result = rank_games(games, Preferences(weights={"price": 1, "reviews": 3}))
    assert [row.game.id for row in result] == [2, 1]


def test_empty_single_and_zero_columns():
    profile = Preferences(weights={"coop": 1})
    assert rank_games([], profile) == []
    assert rank_games([game(1, "A")], profile)[0].score == 1
    result = rank_games([game(2, "B"), game(1, "A")], profile)
    assert [(row.game.id, row.score) for row in result] == [(1, 0.5), (2, 0.5)]


def test_rejects_all_zero_and_unavailable_criteria():
    for weights in ({"price": 0}, {"genres": 5}, {"hours": 4}):
        with pytest.raises(ValueError):
            rank_games([game(1, "A")], Preferences(weights=weights))


def test_personal_criteria_use_genre_share_and_absolute_hours():
    options = [
        game(1, "A", genres=("Ролевая",), hours=9),
        game(2, "B", genres=("Ролевая", "Головоломка"), hours=10),
    ]
    prefs = Preferences(genres=("Ролевая", "Головоломка"), desired_hours=10,
                        weights={"genres": 1, "hours": 1})
    first, second = rank_games(options, prefs)
    assert (first.game.id, first.values["genres"], first.values["hours"]) == (2, 1, 0)
    assert (second.game.id, second.values["genres"], second.values["hours"]) == (0.5, 1)


@pytest.mark.parametrize(
    ("hours_a", "hours_b", "desired", "gap"),
    [(7.15, 32.2, 19.675, 12.525), (13.22, 51.88, 32.55, 19.33)],
)
def test_equal_decimal_duration_gaps_share_the_same_score(hours_a, hours_b, desired, gap):
    options = [
        game(1, "Игра A", hours=hours_a),
        game(2, "Игра B", hours=hours_b),
    ]
    prefs = Preferences(desired_hours=desired, weights={"hours": 1})
    ranking = rank_games(options, prefs)
    assert [row.values["hours"] for row in ranking] == [gap, gap]
    assert [row.score for row in ranking] == [0.5, 0.5]


def test_all_eight_criteria_in_one_ranking():
    options = [
        game(1, "A", 2, 97, disk_gb=3, ram_gb=2, coop=True),
        game(2, "B", 20, 90, disk_gb=10, ram_gb=8, russian=False,
             genres=("Экшен",), hours=20),
    ]
    prefs = Preferences(
        genres=("Головоломка",), desired_hours=10,
        weights={criterion.key: 1 for criterion in CRITERIA},
    )
    winner, other = rank_games(options, prefs)
    assert (winner.game.id, winner.score, other.score) == (1, 1, 0)
    assert winner.values == {
        "price": 2, "disk": 3, "ram": 2, "reviews": 97,
        "genres": 1, "coop": 1, "russian": 1, "hours": 0,
    }
