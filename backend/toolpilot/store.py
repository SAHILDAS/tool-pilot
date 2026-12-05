"""Transactional application records. The graph checkpoint uses its own database."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, event


def now():
    return datetime.now(UTC).isoformat()


def identifier():
    return uuid4().hex


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


SCHEMA = (
    """CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, created TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS messages (
        ordinal INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES sessions(id)
        ON DELETE CASCADE, role TEXT NOT NULL, content TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS runs (
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
        created TEXT NOT NULL, status TEXT NOT NULL, state TEXT NOT NULL, cancel_requested INTEGER NOT NULL DEFAULT 0)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS one_active_run ON runs(session_id)
        WHERE status IN ('created', 'running', 'waiting', 'resuming')""",
    """CREATE TABLE IF NOT EXISTS execution_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES runs(id)
        ON DELETE CASCADE, created TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL)""",
    """CREATE INDEX IF NOT EXISTS event_run ON execution_events(run_id, id)""",
    """CREATE TABLE IF NOT EXISTS approvals (
        id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
        call_id TEXT NOT NULL, binding TEXT NOT NULL, created TEXT NOT NULL, expires TEXT NOT NULL,
        decision TEXT NOT NULL, decided TEXT, UNIQUE(run_id, call_id))""",
    """CREATE TABLE IF NOT EXISTS tool_executions (
        run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
        call_id TEXT NOT NULL, receipt TEXT NOT NULL, PRIMARY KEY(run_id, call_id))""",
    "CREATE TABLE IF NOT EXISTS settings (id TEXT PRIMARY KEY, value TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS tool_configuration (
        id TEXT PRIMARY KEY, enabled INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS tasks (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL, status TEXT NOT NULL,
        priority TEXT NOT NULL, category TEXT NOT NULL, due_date TEXT, minutes INTEGER NOT NULL,
        operation_key TEXT UNIQUE)""",
    """CREATE TABLE IF NOT EXISTS products (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
        price_minor INTEGER NOT NULL, available INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS evaluation_runs (
        id TEXT PRIMARY KEY, created TEXT NOT NULL, report TEXT NOT NULL)""",
)

TASKS = [
    ("T-1", "Review launch checklist", "", "pending", "high", "ops", "2027-01-15", 120),
    ("T-2", "Prepare release notes", "", "pending", "high", "engineering", "2027-01-20", 240),
    ("T-3", "Archive old drafts", "", "completed", "low", "ops", "2027-01-10", 30),
]
PRODUCTS = [
    ("P-1", "Desk lamp", "office", 199900, 1),
    ("P-2", "Keyboard", "electronics", 349900, 1),
    ("P-3", "Monitor", "electronics", 1399900, 0),
]


def seed(connection):
    connection.exec_driver_sql("INSERT OR IGNORE INTO tasks VALUES (?,?,?,?,?,?,?,?,NULL)", TASKS)
    connection.exec_driver_sql("INSERT OR IGNORE INTO products VALUES (?,?,?,?,?)", PRODUCTS)


class Store:
    def __init__(self, directory=None):
        directory = Path(directory or os.getenv("TOOLPILOT_DATA_DIR", ".toolpilot")).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        self.checkpoint = directory / "checkpoints.db"
        self.engine = create_engine(f"sqlite:///{directory / 'application.db'}")

        @event.listens_for(self.engine, "connect")
        def configure(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=5000")

    def initialize(self):
        with self.engine.begin() as conn:
            for statement in SCHEMA:
                conn.exec_driver_sql(statement)
            seed(conn)

    def rows(self, query, args=()):
        with self.engine.connect() as conn:
            return [dict(row) for row in conn.exec_driver_sql(query, args).mappings()]

    def one(self, query, args=()):
        return next(iter(self.rows(query, args)), None)

    def write(self, query, args=()):
        with self.engine.begin() as conn:
            return conn.exec_driver_sql(query, args).rowcount

    def state(self, run_id):
        row = self.one("SELECT state FROM runs WHERE id=?", (run_id,))
        return json.loads(row["state"]) if row else None

    @staticmethod
    def emit(conn, run_id, kind, detail):
        conn.exec_driver_sql(
            "INSERT INTO execution_events(run_id,created,kind,detail) VALUES (?,?,?,?)",
            (run_id, now(), kind, encode(detail)),
        )

    def save(self, state, kind, detail=None):
        with self.engine.begin() as conn:
            conn.exec_driver_sql(
                "UPDATE runs SET state=?,status=? WHERE id=?",
                (encode(state), state["status"], state["id"]),
            )
            self.emit(conn, state["id"], kind, detail if detail is not None else {})
            if state["status"] == "completed" and kind == "terminal":
                conn.exec_driver_sql(
                    "INSERT INTO messages(session_id,role,content) VALUES (?,'assistant',?)",
                    (state["session_id"], state["result"]),
                )
