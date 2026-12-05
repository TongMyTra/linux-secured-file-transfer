import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock


class AuditLog:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, event TEXT NOT NULL,
                actor TEXT NOT NULL, target TEXT, status TEXT NOT NULL, detail TEXT NOT NULL)""")

    def _connect(self):
        return sqlite3.connect(self.path)

    def record(self, event: str, actor: str, status: str, target: str = "", detail: str = ""):
        with self._lock, self._connect() as db:
            db.execute("INSERT INTO audit_events(ts,event,actor,target,status,detail) VALUES(?,?,?,?,?,?)",
                       (datetime.now(timezone.utc).isoformat(), event, actor, target, status, detail[:1000]))

    def recent(self, limit: int = 100) -> list[dict]:
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("SELECT * FROM audit_events ORDER BY id DESC LIMIT ?", (max(1, min(limit, 500)),)).fetchall()
        return [dict(row) for row in rows]

