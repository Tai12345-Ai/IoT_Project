"""Lớp truy cập SQLite mỏng. Toàn bộ truy cập chạy trên một event loop."""
import sqlite3
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")


class Database:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA.read_text(encoding="utf-8"))

    def execute(self, sql: str, params=()) -> sqlite3.Cursor:
        return self.conn.execute(sql, params)

    def all(self, sql: str, params=()) -> list[dict]:
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params=()) -> dict | None:
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def insert(self, table: str, values: dict, or_ignore: bool = False) -> sqlite3.Cursor:
        cols = ",".join(values)
        marks = ",".join("?" * len(values))
        verb = "INSERT OR IGNORE" if or_ignore else "INSERT"
        return self.conn.execute(f"{verb} INTO {table} ({cols}) VALUES ({marks})", tuple(values.values()))

    def close(self):
        self.conn.close()
