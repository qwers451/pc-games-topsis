import hashlib
import re
import secrets
from dataclasses import dataclass
from time import time

from app.application.events import PreferencesUpdated, RecommendationsCalculated, publish
from app.domain.models import Preferences, RankedGame, Session, User
from app.domain.topsis import rank_games

SESSION_SECONDS = 8 * 60 * 60


def hash_password(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32).hex()


class AccountService:
    def __init__(self, database):
        self.database = database

    def register(self, email: str, password: str, *, is_admin=False) -> User:
        email = email.strip().lower()
        if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("Введите адрес электронной почты.")
        if not 8 <= len(password) <= 128:
            raise ValueError("Пароль должен содержать от 8 до 128 символов.")
        salt = secrets.token_bytes(16)
        stored_hash = f"{salt.hex()}:{hash_password(password, salt)}"
        with self.database.transaction() as work:
            return work.accounts.add_user(email, stored_hash, is_admin)

    def authenticate(self, email: str, password: str) -> User | None:
        if len(email) > 254 or not 8 <= len(password) <= 128:
            return None
        with self.database.transaction() as work:
            user, stored_hash = work.accounts.credentials(email.strip().lower())
        # Сходная вычислительная нагрузка для существующего и неизвестного адреса.
        salt_hex, expected = stored_hash.split(":") if stored_hash else ("00" * 16, "00" * 32)
        actual = hash_password(password, bytes.fromhex(salt_hex))
        return user if secrets.compare_digest(actual, expected) else None

    def user(self, user_id: int) -> User | None:
        with self.database.transaction() as work:
            return work.accounts.find_user(user_id)

    def preferences(self, user_id: int) -> Preferences:
        with self.database.transaction() as work:
            return work.accounts.preferences(user_id)

    def save_preferences(self, user_id: int, preferences: Preferences) -> None:
        preferences.effective_weights()
        with self.database.transaction() as work:
            work.accounts.save_preferences(user_id, preferences)
            publish(PreferencesUpdated(user_id), work)

    def session(self, token: str | None) -> Session | None:
        if not token:
            return None
        with self.database.transaction() as work:
            return work.accounts.session(token, int(time()))

    def new_session(self, user_id: int | None = None, previous: str | None = None) -> Session:
        now = int(time())
        session = Session(secrets.token_urlsafe(32), secrets.token_urlsafe(32), user_id, now + SESSION_SECONDS)
        with self.database.transaction() as work:
            if previous:
                work.accounts.revoke_session(previous)
            work.accounts.save_session(session, now)
        return session

    def revoke_session(self, token: str) -> None:
        with self.database.transaction() as work:
            work.accounts.revoke_session(token)


@dataclass(frozen=True)
class RecommendationResult:
    ranking: list[RankedGame]
    preferences: Preferences


class RecommendationService:
    def __init__(self, database):
        self.database = database

    def build_recommendations(self, user_id: int, *, genre="", coop=False,
                              russian=False, max_price=None) -> RecommendationResult:
        # Профиль, каталог и запись результата должны относиться к одному состоянию базы.
        with self.database.transaction(immediate=True) as work:
            prefs = work.accounts.preferences(user_id)
            candidates = [
                game for game in work.games.list()
                if prefs.accepts(game)
                and (not genre or genre in game.genres)
                and (not coop or game.coop)
                and (not russian or game.russian)
                and (max_price is None or game.price <= max_price)
            ]
            ranking = rank_games(candidates, prefs)
            top_id = ranking[0].game.id if ranking else None
            publish(RecommendationsCalculated(user_id, len(candidates), top_id), work)
            return RecommendationResult(ranking, prefs)
