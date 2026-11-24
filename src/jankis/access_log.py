"""Access log: records when each section was last read (stored in .access.json).

Agents never see this file. The nightly maintenance uses it to find sections nobody has read
for a long time. Keys look like "python.md#Tooling", values are dates like "2026-11-21".
"""

import json
import threading
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

from jankis.files import write_atomically

ACCESS_LOG_FILE = ".access.json"

# A maintenance run reads almost everything. That says nothing about what is useful, so reads
# do not count for a while after it started.
MAINTENANCE_PAUSE_SECONDS = 30 * 60


class AccessLog:
    """Remembers the last read date per section."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.monotonic) -> None:
        self._path = path
        self._clock = clock
        self._lock = threading.Lock()
        self._paused_until: float | None = None

    def pause(self) -> None:
        """A maintenance run has started: ignore reads for a while."""
        self._paused_until = self._clock() + MAINTENANCE_PAUSE_SECONDS

    def record_read(self, note_name: str, heading: str, day: date) -> None:
        if self._paused_until is not None and self._clock() < self._paused_until:
            return
        with self._lock:
            entries = self.last_reads()
            entries[f"{note_name}#{heading}"] = day.isoformat()
            write_atomically(self._path, json.dumps(entries, indent=2, sort_keys=True) + "\n")

    def last_reads(self) -> dict[str, str]:
        """All entries, e.g. {"python.md#Tooling": "2026-11-21"}."""
        if not self._path.exists():
            return {}
        return json.loads(self._path.read_text(encoding="utf-8"))
