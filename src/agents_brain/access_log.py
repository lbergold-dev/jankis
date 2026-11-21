"""Access log: records when each section was last read (stored in .access.json).

Agents never see this file. The nightly maintenance uses it to find sections nobody has read
for a long time. Keys look like "python.md#Tooling", values are dates like "2026-11-21".
"""

import json
import os
import threading
from datetime import date
from pathlib import Path

ACCESS_LOG_FILE = ".access.json"


class AccessLog:
    """Remembers the last read date per section."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()

    def record_read(self, note_name: str, heading: str, day: date) -> None:
        with self._lock:
            entries = self.last_reads()
            entries[f"{note_name}#{heading}"] = day.isoformat()
            self._save(entries)

    def last_reads(self) -> dict[str, str]:
        """All entries, e.g. {"python.md#Tooling": "2026-11-21"}."""
        if not self._path.exists():
            return {}
        return json.loads(self._path.read_text(encoding="utf-8"))

    def _save(self, entries: dict[str, str]) -> None:
        temporary = self._path.with_name(f"{self._path.name}.tmp")
        temporary.write_text(json.dumps(entries, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(temporary, self._path)
