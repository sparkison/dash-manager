"""dash-manager's own SQLite database: which apps are installed and how they're set up. The apps keep their own."""
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS apps (
  id            TEXT PRIMARY KEY,
  repo          TEXT,                            -- owner/name; NULL when installed from a file
  version       TEXT NOT NULL,
  code          TEXT NOT NULL,                   -- folder in DATA_DIR/code/<id>
  manifest      TEXT NOT NULL,                   -- JSON, see bundles.Manifest
  port          INTEGER NOT NULL UNIQUE,
  enabled       INTEGER NOT NULL DEFAULT 1,      -- 0: stopped on purpose
  password_mode TEXT NOT NULL DEFAULT 'none',    -- 'none' | 'shared' | 'own'
  password      TEXT NOT NULL DEFAULT '',        -- used when 'own'
  private       INTEGER NOT NULL DEFAULT 0,
  options       TEXT NOT NULL DEFAULT '{}',      -- JSON, values for the manifest's settings
  latest        TEXT,                            -- JSON, newest release on GitHub; see releases.py
  pending       TEXT,                            -- JSON, an update that hasn't proven itself yet
  share         TEXT NOT NULL DEFAULT 'home',    -- who sees its summary: 'home' | 'everywhere' | 'nobody'
  summary       TEXT                             -- JSON, the last one it gave; see summaries.py
);
-- What was last read from the linked calendars, each time of a repeating event on its own; see calendars.py
CREATE TABLE IF NOT EXISTS calendar_events (
  calendar_id TEXT NOT NULL,
  uid         TEXT NOT NULL,
  title       TEXT NOT NULL,
  location    TEXT NOT NULL,
  start       TEXT NOT NULL,                     -- a day, or a time in UTC
  end         TEXT NOT NULL,
  all_day     INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS calendar_events_start ON calendar_events (start);
"""
JSON_COLUMNS = {"manifest", "options", "latest", "pending", "summary"}
# Not in the first version
ADDED = {"share": "TEXT NOT NULL DEFAULT 'home'", "summary": "TEXT"}


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        path.chmod(0o600)  # it holds the apps' passwords
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.executescript(SCHEMA)
            columns = {c["name"] for c in self.query("PRAGMA table_info(apps)")}
            for name, kind in ADDED.items():
                if name not in columns:
                    self._conn.execute(f"ALTER TABLE apps ADD COLUMN {name} {kind}")

    def query(self, sql: str, params: tuple | list = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def get_setting(self, key: str, default: Any = None) -> Any:
        rows = self.query("SELECT value FROM settings WHERE key = ?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_setting(self, key: str, value: Any) -> None:
        self.query("INSERT INTO settings (key, value) VALUES (?, ?) "
                   "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))

    def replace_events(self, calendar_id: str, events: list[dict]) -> None:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.execute("DELETE FROM calendar_events WHERE calendar_id = ?", (calendar_id,))
                self._conn.executemany(
                    "INSERT INTO calendar_events VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [(calendar_id, *(e[k] for k in ("uid", "title", "location", "start", "end", "all_day")))
                     for e in events])
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    # --- apps ----------------------------------------------------------------------
    def apps(self) -> list[dict]:
        """In the order chosen on the admin page, then the newer ones."""
        place = {app_id: i for i, app_id in enumerate(self.get_setting("order", []))}
        apps = [self._app(r) for r in self.query("SELECT * FROM apps ORDER BY rowid")]
        return sorted(apps, key=lambda a: place.get(a["id"], len(place)))

    def app(self, app_id: str) -> dict | None:
        rows = self.query("SELECT * FROM apps WHERE id = ?", (app_id,))
        return self._app(rows[0]) if rows else None

    @staticmethod
    def _app(row: dict) -> dict:
        row = {k: json.loads(v) if k in JSON_COLUMNS and v else v for k, v in row.items()}
        return {**row, "enabled": bool(row["enabled"]), "private": bool(row["private"])}

    @staticmethod
    def _values(fields: dict) -> list:
        return [json.dumps(v) if k in JSON_COLUMNS and v is not None else v for k, v in fields.items()]

    def add_app(self, fields: dict) -> None:
        self.query(f"INSERT INTO apps ({', '.join(fields)}) VALUES ({', '.join('?' * len(fields))})",
                   self._values(fields))

    def update_app(self, app_id: str, fields: dict) -> None:
        self.query(f"UPDATE apps SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                   [*self._values(fields), app_id])

    def remove_app(self, app_id: str) -> None:
        self.query("DELETE FROM apps WHERE id = ?", (app_id,))
