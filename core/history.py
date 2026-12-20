"""Persistent JSON transcription history for VictusFlow."""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class HistoryEntry:
    id: str
    timestamp: str
    text: str
    raw_text: str
    duration_seconds: float
    word_count: int
    mode: str
    language: str


class HistoryStore:
    """Thread-safe JSON file store for transcription history."""

    def __init__(self, history_path: Path, max_entries: int = 200) -> None:
        self.history_path = Path(history_path)
        self.max_entries = max_entries
        self._lock = threading.Lock()

    def _read_all(self) -> list[dict[str, Any]]:
        if not self.history_path.is_file():
            return []
        try:
            data = json.loads(self.history_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    def _write_all(self, entries: list[dict[str, Any]]) -> None:
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        self.history_path.write_text(
            json.dumps(entries, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def add(
        self,
        text: str,
        raw_text: str,
        duration_seconds: float,
        mode: str,
        language: str,
    ) -> dict[str, Any]:
        entry = asdict(
            HistoryEntry(
                id=uuid.uuid4().hex[:12],
                timestamp=datetime.now(timezone.utc).isoformat(),
                text=text,
                raw_text=raw_text,
                duration_seconds=round(duration_seconds, 2),
                word_count=len(text.split()),
                mode=mode,
                language=language,
            )
        )
        with self._lock:
            entries = self._read_all()
            entries.insert(0, entry)
            entries = entries[: self.max_entries]
            self._write_all(entries)
        return entry

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read_all()

    def delete(self, entry_id: str) -> bool:
        with self._lock:
            entries = self._read_all()
            filtered = [e for e in entries if e.get("id") != entry_id]
            if len(filtered) == len(entries):
                return False
            self._write_all(filtered)
            return True

    def clear(self) -> None:
        with self._lock:
            self._write_all([])
