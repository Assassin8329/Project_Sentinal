"""SQLite persistence for incidents, timelines and recovery actions."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

from sentora.runtime.backend import ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY, title TEXT, service TEXT, severity TEXT, status TEXT,
    opened REAL, closed REAL, owner TEXT, affected TEXT, signature TEXT, diagnosis TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT, ts REAL, text TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS actions (
    id TEXT PRIMARY KEY, incident_id TEXT, kind TEXT, service TEXT, risk TEXT,
    requested_by TEXT, approved_by TEXT, state TEXT, ts REAL, params TEXT, result TEXT,
    rationale TEXT
);
"""


class Store:
    def __init__(self, path: Path | str | None = None) -> None:
        if path is None:
            (ROOT / ".runtime").mkdir(exist_ok=True)
            path = ROOT / ".runtime" / "sentora.db"
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._db.executescript(SCHEMA)

    # -- helpers -----------------------------------------------------------
    def _exec(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _all(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    def _next_id(self, prefix: str, table: str) -> str:
        row = self._all(f"SELECT COUNT(*) AS n FROM {table}")[0]
        return f"{prefix}-{row['n'] + 1:03d}"

    # -- incidents ---------------------------------------------------------
    def create_incident(self, title: str, service: str, severity: str,
                        affected: list[str], signature: str) -> str:
        iid = self._next_id("INC", "incidents")
        self._exec(
            "INSERT INTO incidents VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (iid, title, service, severity, "Open", time.time(), None,
             "Sentora agent", json.dumps(affected), signature, None),
        )
        return iid

    def update_incident(self, iid: str, **fields) -> None:
        for key in ("affected", "diagnosis"):
            if key in fields and not isinstance(fields[key], str):
                fields[key] = json.dumps(fields[key])
        cols = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE incidents SET {cols} WHERE id=?", (*fields.values(), iid))

    def get_incident(self, iid: str) -> dict | None:
        rows = self._all("SELECT * FROM incidents WHERE id=?", (iid,))
        return self._decode_incident(rows[0]) if rows else None

    def list_incidents(self, only_open: bool = False) -> list[dict]:
        sql = "SELECT * FROM incidents"
        if only_open:
            sql += " WHERE status != 'Resolved' AND status != 'Escalated'"
        return [self._decode_incident(r) for r in self._all(sql + " ORDER BY opened DESC")]

    @staticmethod
    def _decode_incident(row: dict) -> dict:
        row["affected"] = json.loads(row["affected"] or "[]")
        row["diagnosis"] = json.loads(row["diagnosis"]) if row["diagnosis"] else None
        return row

    # -- timeline ----------------------------------------------------------
    def add_event(self, iid: str, text: str, detail: str = "") -> None:
        self._exec("INSERT INTO events (incident_id, ts, text, detail) VALUES (?,?,?,?)",
                   (iid, time.time(), text, detail))

    def events(self, iid: str) -> list[dict]:
        return self._all("SELECT ts, text, detail FROM events WHERE incident_id=? ORDER BY ts DESC, id DESC", (iid,))

    # -- actions -----------------------------------------------------------
    def create_action(self, iid: str, kind: str, service: str, risk: str,
                      requested_by: str, state: str, params: dict, rationale: str) -> str:
        aid = self._next_id("ACT", "actions")
        self._exec(
            "INSERT INTO actions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (aid, iid, kind, service, risk, requested_by, None, state, time.time(),
             json.dumps(params), None, rationale),
        )
        return aid

    def update_action(self, aid: str, **fields) -> None:
        for key in ("params", "result"):
            if key in fields and not isinstance(fields[key], str):
                fields[key] = json.dumps(fields[key])
        cols = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE actions SET {cols} WHERE id=?", (*fields.values(), aid))

    def get_action(self, aid: str) -> dict | None:
        rows = self._all("SELECT * FROM actions WHERE id=?", (aid,))
        return self._decode_action(rows[0]) if rows else None

    def list_actions(self, iid: str | None = None) -> list[dict]:
        if iid:
            rows = self._all("SELECT * FROM actions WHERE incident_id=? ORDER BY ts DESC", (iid,))
        else:
            rows = self._all("SELECT * FROM actions ORDER BY ts DESC")
        return [self._decode_action(r) for r in rows]

    @staticmethod
    def _decode_action(row: dict) -> dict:
        row["params"] = json.loads(row["params"] or "{}")
        row["result"] = json.loads(row["result"]) if row["result"] else None
        return row

    def successful_resolutions(self, signature: str) -> list[dict]:
        """Past verified fixes for the same failure signature (knowledge base)."""
        return self._all(
            "SELECT a.kind, a.service, COUNT(*) AS n FROM actions a JOIN incidents i "
            "ON a.incident_id=i.id WHERE i.signature=? AND a.state='Verified' "
            "GROUP BY a.kind, a.service ORDER BY n DESC", (signature,))
