"""Files: the one way Jankis saves a file, used for notes, the archive, log.md and .access.json."""

import os
from pathlib import Path


def write_atomically(path: Path, text: str) -> None:
    """Write to a temporary file first, then swap it in. A crash never leaves half a file."""
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
