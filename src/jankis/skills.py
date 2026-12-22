"""Skills: reads the skill folders of the vault and hands them to the apps. Read-only.

A skill is a folder `skills/<name>/` with a SKILL.md (open standard, https://agentskills.io).
An app gets it in one of three ways:

- as a real skill, if the app can load skills from a server: VaultSkillsProvider
- as text through a tool: read_skill_files
- as one packed text, so that its scripts can run from a real folder: pack_skill

The folders are read again for every request (a few milliseconds), so a change on disk is served
without a restart. Files are only served out of what was found in the folder; a path from an agent
never touches the disk.
"""

import asyncio
import base64
import hashlib
import io
import tarfile
from dataclasses import dataclass
from pathlib import Path

from fastmcp.skills import Skill
from fastmcp.skills.provider import SkillCatalogProvider
from pydantic import ValidationError

from jankis.guards import SKILLS_FOLDER
from jankis.vault import VaultError

MAIN_FILE = "SKILL.md"

# Characters of a file per tool answer. Some apps cut or refuse longer answers.
PART_LENGTH = 40_000


@dataclass(frozen=True)
class Skills:
    """What is in the skills folder. A broken skill never keeps the others from loading."""

    valid: dict[str, Skill]
    broken: dict[str, str]  # folder name -> what is wrong with it


class VaultSkillsProvider(SkillCatalogProvider):
    """Serves the skills of the vault to apps that load real skills (MCP Skills extension)."""

    def __init__(self, vault_root: Path) -> None:
        super().__init__()
        self._vault_root = vault_root

    async def load_skills(self) -> dict[str, Skill]:
        """FastMCP calls this once per request."""
        return (await asyncio.to_thread(load_skills, self._vault_root)).valid


def load_skills(vault_root: Path) -> Skills:
    """Read every skill folder. FastMCP checks it against the standard (name, limits, ...)."""
    skills = Skills(valid={}, broken={})
    root = vault_root / SKILLS_FOLDER
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        if folder.name.startswith(".") or not folder.is_dir():
            continue
        try:
            skill = Skill.from_files(_read_files(folder))
            if skill.name != folder.name:
                raise ValueError(f"the folder must be named like the skill, '{skill.name}'")
            skills.valid[folder.name] = skill
        except (OSError, ValueError) as error:
            skills.broken[folder.name] = _reason(error)
    return skills


def read_skill_files(vault_root: Path, name: str, files: str, part: int) -> str:
    """One text file of a skill or several (separated by commas), in parts.

    Several at once save the agent a call each. SKILL.md comes with the list of all files.
    """
    skill = _find_skill(vault_root, name)
    paths = [path.strip() for path in files.split(",")]
    texts = []
    for path in paths:
        text = _as_text(skill.files.get(path, b""))
        if path not in skill.files or text is None:
            raise VaultError(
                f"'{skill.name}' has no text file '{path}'. Files: {_file_list(skill)}"
            )
        texts.append(f"=== {path} ===\n{text}")
    answer = "\n\n".join(texts)
    parts = -(-len(answer) // PART_LENGTH)  # rounded up
    if not 1 <= part <= parts:
        raise VaultError(f"'{files}' has {parts} part(s), there is no part {part}.")

    header = f"{skill.name}, part {part} of {parts}"
    if MAIN_FILE in paths:
        header += f"\nfiles: {_file_list(skill)}"
    return f"{header}\n\n{answer[(part - 1) * PART_LENGTH : part * PART_LENGTH]}"


def pack_skill(vault_root: Path, name: str) -> str:
    """The whole skill as base64 text of a .tar.gz, with the skill's folder at the top."""
    skill = _find_skill(vault_root, name)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for path, content in skill.files.items():
            entry = tarfile.TarInfo(f"{skill.name}/{path}")
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    data = buffer.getvalue()
    checksum = hashlib.sha256(data).hexdigest()
    return (
        f"BEGIN {skill.name}.tar.gz sha256 {checksum}\n"
        f"{base64.encodebytes(data).decode('ascii')}END {skill.name}.tar.gz"
    )


def _read_files(folder: Path) -> dict[str, bytes]:
    """All files of a skill by their path in it.

    Hidden files (.DS_Store) and .zip files are left out, because Claude refuses a skill that has
    one. A symlink could point out of the vault, so it makes the skill invalid.
    """
    files = {}
    for path in sorted([folder, *folder.rglob("*")]):
        relative = path.relative_to(folder)
        if path.is_symlink():
            raise ValueError(f"it contains a symlink: {relative}")
        is_hidden = any(name.startswith(".") for name in relative.parts)
        if path.is_file() and not is_hidden and path.suffix.lower() != ".zip":
            files[relative.as_posix()] = path.read_bytes()
    return files


def _find_skill(vault_root: Path, name: str) -> Skill:
    """Accepts the name as links write it ('skills/goodnotes') and without the folder."""
    name = name.strip().removeprefix(f"{SKILLS_FOLDER}/")
    skills = load_skills(vault_root)
    if name in skills.broken:
        raise VaultError(f"The skill '{name}' cannot be loaded: {skills.broken[name]}")
    if name not in skills.valid:
        known = ", ".join(skills.valid) or "none"
        raise VaultError(f"There is no skill '{name}'. Skills: {known}")
    return skills.valid[name]


def _file_list(skill: Skill) -> str:
    """Every file with its length in characters, e.g. 'SKILL.md (5,065), a4.pdf (binary)'."""
    entries = []
    for path, content in skill.files.items():
        text = _as_text(content)
        entries.append(f"{path} ({'binary' if text is None else f'{len(text):,}'})")
    return ", ".join(entries)


def _as_text(content: bytes) -> str | None:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _reason(error: Exception) -> str:
    """What is wrong, in one line. Pydantic's own text would spread over several."""
    if isinstance(error, ValidationError):
        return error.errors()[0]["msg"].removeprefix("Value error, ")
    return str(error).partition("\n")[0]
