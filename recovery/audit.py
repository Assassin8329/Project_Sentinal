"""Append-only audit logging for Project Sentinel recovery and AI decisions."""

from __future__ import annotations

import json
import os
from threading import Lock
from typing import Any, Callable, Optional

from ai_engine.schemas import AuditEventType, AuditLogEntry, RiskLevel


class AuditLogger:
    """Append-only audit logger with JSONL persistence and optional backend hook."""

    def __init__(
        self,
        log_path: Optional[str] = None,
        sink_callback: Optional[Callable[[AuditLogEntry], None]] = None,
    ) -> None:
        self.log_path = log_path
        self.sink_callback = sink_callback
        self._entries: list[AuditLogEntry] = []
        self._lock = Lock()

        if self.log_path:
            parent = os.path.dirname(os.path.abspath(self.log_path))
            if parent:
                os.makedirs(parent, exist_ok=True)

    def record(
        self,
        event_type: AuditEventType,
        incident_id: str,
        service: str,
        actor: str,
        proposal_id: Optional[str] = None,
        action_id: Optional[str] = None,
        risk_level: Optional[RiskLevel] = None,
        details: Optional[dict[str, Any]] = None,
    ) -> AuditLogEntry:
        """Append a new immutable audit entry."""
        entry = AuditLogEntry(
            event_type=event_type,
            incident_id=incident_id,
            proposal_id=proposal_id,
            service=service,
            actor=actor,
            action_id=action_id,
            risk_level=risk_level,
            details=dict(details or {}),
        )
        with self._lock:
            self._entries.append(entry)
            if self.log_path:
                with open(self.log_path, "a", encoding="utf-8") as fh:
                    fh.write(entry.model_dump_json() + "\n")
            if self.sink_callback is not None:
                self.sink_callback(entry)
        return entry

    def entries(
        self,
        incident_id: Optional[str] = None,
        proposal_id: Optional[str] = None,
    ) -> list[AuditLogEntry]:
        """Return a copy of audit entries, optionally filtered."""
        with self._lock:
            result = list(self._entries)
        if incident_id is not None:
            result = [e for e in result if e.incident_id == incident_id]
        if proposal_id is not None:
            result = [e for e in result if e.proposal_id == proposal_id]
        return result

    def read_jsonl(self) -> list[dict[str, Any]]:
        """Read persisted JSONL entries from disk if log_path is configured."""
        if not self.log_path or not os.path.exists(self.log_path):
            return []
        with open(self.log_path, "r", encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
