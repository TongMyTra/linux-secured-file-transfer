import sqlite3
import os
from datetime import date, datetime, timezone
from pathlib import Path
from threading import Lock


class AuditLog:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        previous_umask = os.umask(0o077)
        try:
            with self._connect() as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("""CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, event TEXT NOT NULL,
                    actor TEXT NOT NULL, target TEXT, status TEXT NOT NULL, detail TEXT NOT NULL)""")
        finally:
            os.umask(previous_umask)
        os.chmod(self.path.parent, 0o700)
        if self.path.exists():
            os.chmod(self.path, 0o600)
        self._lock = Lock()

    def _connect(self):
        return sqlite3.connect(self.path)

    def record(self, event: str, actor: str, status: str, target: str = "", detail: str = ""):
        with self._lock, self._connect() as db:
            db.execute("INSERT INTO audit_events(ts,event,actor,target,status,detail) VALUES(?,?,?,?,?,?)",
                       (datetime.now(timezone.utc).isoformat(), event, actor, target, status, detail[:1000]))

    def search(
        self,
        limit: int = 100,
        query: str = "",
        event: str = "",
        status: str = "",
        since: date | None = None,
        until: date | None = None,
    ) -> list[dict]:
        clauses: list[str] = []
        parameters: list[object] = []
        if query:
            clauses.append("(event LIKE ? ESCAPE '\\' OR actor LIKE ? ESCAPE '\\' OR target LIKE ? ESCAPE '\\' OR detail LIKE ? ESCAPE '\\')")
            escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            parameters.extend([pattern] * 4)
        if event:
            clauses.append("event = ?")
            parameters.append(event)
        if status:
            clauses.append("status = ?")
            parameters.append(status)
        if since:
            clauses.append("ts >= ?")
            parameters.append(datetime.combine(since, datetime.min.time(), timezone.utc).isoformat())
        if until:
            clauses.append("ts < ?")
            parameters.append(datetime.combine(until, datetime.max.time(), timezone.utc).isoformat())
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                f"SELECT * FROM audit_events{where} ORDER BY id DESC LIMIT ?",
                (*parameters, max(1, min(limit, 500))),
            ).fetchall()
        return [dict(row) for row in rows]

    def recent(self, limit: int = 100) -> list[dict]:
        return self.search(limit=limit)
