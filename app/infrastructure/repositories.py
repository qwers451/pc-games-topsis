import json
from dataclasses import asdict

from app.domain.models import Game, Preferences, Session, User


class Accounts:
    def __init__(self, connection):
        self.connection = connection

    @staticmethod
    def _user(row):
        return User(row["id"], row["email"], bool(row["is_admin"])) if row else None

    def find_user(self, user_id):
        row = self.connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self._user(row)

    def credentials(self, email):
        row = self.connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        return (self._user(row), row["password_hash"]) if row else (None, None)

    def add_user(self, email, password_hash, is_admin):
        cursor = self.connection.execute(
            "INSERT INTO users (email, password_hash, is_admin) VALUES (?, ?, ?) "
            "ON CONFLICT(email) DO NOTHING", (email, password_hash, is_admin),
        )
        if not cursor.rowcount:
            raise ValueError("Аккаунт с таким адресом уже существует.")
        return User(cursor.lastrowid, email, is_admin)

    def preferences(self, user_id):
        row = self.connection.execute(
            "SELECT data FROM preferences WHERE user_id = ?", (user_id,)
        ).fetchone()
        if row is None:
            return Preferences()
        data = json.loads(row["data"])
        data["genres"] = tuple(data["genres"])
        return Preferences(**data)

    def save_preferences(self, user_id, preferences):
        self.connection.execute(
            "INSERT INTO preferences (user_id, data) VALUES (?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET data = excluded.data",
            (user_id, json.dumps(asdict(preferences), ensure_ascii=False)),
        )

    def save_session(self, session, now):
        self.connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        self.connection.execute(
            "INSERT INTO sessions (token, csrf, user_id, expires_at) VALUES (?, ?, ?, ?)",
            (session.token, session.csrf, session.user_id, session.expires_at),
        )

    def session(self, token, now):
        row = self.connection.execute(
            "SELECT * FROM sessions WHERE token = ? AND expires_at > ?", (token, now)
        ).fetchone()
        return Session(**dict(row)) if row else None

    def revoke_session(self, token):
        self.connection.execute("DELETE FROM sessions WHERE token = ?", (token,))


class Games:
    def __init__(self, connection):
        self.connection = connection

    @staticmethod
    def _game(row):
        data = dict(row)
        data["genres"] = tuple(json.loads(data["genres"]))
        data["coop"] = bool(data["coop"])
        data["russian"] = bool(data["russian"])
        return Game(**data)

    def list(self):
        rows = self.connection.execute("SELECT * FROM games ORDER BY title COLLATE NOCASE, id")
        return [self._game(row) for row in rows]

    def get(self, game_id):
        row = self.connection.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
        return self._game(row) if row else None

    @staticmethod
    def _values(game):
        data = asdict(game)
        data["genres"] = json.dumps(data["genres"], ensure_ascii=False)
        return data

    def save(self, game, *, replace=True):
        # Имена столбцов берём из модели, значения передаём через параметры SQL.
        data = self._values(game)
        columns = list(data)
        placeholders = ", ".join("?" for _ in columns)
        if replace:
            updates = ", ".join(f"{name} = excluded.{name}" for name in columns if name != "id")
            conflict = f"ON CONFLICT(id) DO UPDATE SET {updates}"
        else:
            conflict = "ON CONFLICT(id) DO NOTHING"
        cursor = self.connection.execute(
            f"INSERT INTO games ({', '.join(columns)}) VALUES ({placeholders}) {conflict}",
            [data[name] for name in columns],
        )
        if not cursor.rowcount:
            raise ValueError("Игра с таким идентификатором уже существует.")

    def update(self, game):
        data = self._values(game)
        game_id = data.pop("id")
        assignments = ", ".join(f"{name} = ?" for name in data)
        cursor = self.connection.execute(
            f"UPDATE games SET {assignments} WHERE id = ?", (*data.values(), game_id)
        )
        return cursor.rowcount > 0

    def delete(self, game_id):
        return self.connection.execute("DELETE FROM games WHERE id = ?", (game_id,)).rowcount > 0


class EventLog:
    def __init__(self, connection):
        self.connection = connection

    def append(self, kind, user_id, payload):
        self.connection.execute(
            "INSERT INTO events (kind, user_id, payload) VALUES (?, ?, ?)",
            (kind, user_id, json.dumps(payload, ensure_ascii=False)),
        )
