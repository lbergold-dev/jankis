"""`jankis init`: start a new vault from the template that ships inside the package.

One way for everyone: a local user after `uv tool install jankis`, and `deploy/setup.sh` on a
server, both get exactly these start files.
"""

import shutil
from importlib.resources import as_file, files
from pathlib import Path

TEMPLATE = files("jankis") / "vault_template"


class InitError(Exception):
    """Raised when the folder cannot take a new vault."""


def create_vault(folder: Path) -> list[str]:
    """Copy the start files into the folder. Returns the names of the files created.

    The folder may be new or empty. A cloned, still empty Git repository (only `.git`) is fine
    too; anything else is refused, so an existing vault is never overwritten.
    """
    folder = folder.expanduser()
    if folder.exists():
        if not folder.is_dir():
            raise InitError(f"{folder} is a file, not a folder.")
        if any(entry.name != ".git" for entry in folder.iterdir()):
            raise InitError(f"{folder} is not empty. Choose a new or empty folder.")
    folder.mkdir(parents=True, exist_ok=True)
    with as_file(TEMPLATE) as source:
        shutil.copytree(source, folder, dirs_exist_ok=True)
        return sorted(path.name for path in Path(source).iterdir())
