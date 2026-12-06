"""SessionStore implementation: SQLite (M2, D-24). Same port as InMemorySessionStore."""
from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import asdict
from pathlib import Path

from novamart.domain.models import SessionState


class SqliteSessionStore:
    def __init__(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()  # FastAPI runs sync endpoints in a thread pool
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, state TEXT NOT NULL)")
        self._db.commit()

    def exists(self, conversation_id: str) -> bool:
        with self._lock:
            row = self._db.execute("SELECT 1 FROM sessions WHERE id = ?", (conversation_id,)).fetchone()
        return row is not None

    def get(self, conversation_id: str) -> SessionState:
        with self._lock:
            row = self._db.execute("SELECT state FROM sessions WHERE id = ?", (conversation_id,)).fetchone()
        if row is None:
            return SessionState(conversation_id)
        data = json.loads(row[0])
        data["escalated_reasons"] = set(data["escalated_reasons"])
        return SessionState(**data)

    def save(self, session: SessionState) -> None:
        data = asdict(session)
        data["escalated_reasons"] = sorted(session.escalated_reasons)
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO sessions (id, state) VALUES (?, ?)",
                             (session.conversation_id, json.dumps(data)))
            self._db.commit()
