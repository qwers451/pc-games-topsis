import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from app.infrastructure.repositories import Accounts, EventLog, Games


class UnitOfWork:
    def __init__(self, connection):
        self.accounts = Accounts(connection)
        self.games = Games(connection)
        self.event_log = EventLog(connection)


class Database:
    def __init__(self, path):
        self.path = Path(path)

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection

    @contextmanager
    def transaction(self, *, immediate=False):
        # Контекст соединения сохраняет все изменения либо откатывает их вместе.
        with self.connect() as connection:
            if immediate:
                # Для чтения с последующей записью захватываем право записи заранее.
                connection.execute("BEGIN IMMEDIATE")
            yield UnitOfWork(connection)
