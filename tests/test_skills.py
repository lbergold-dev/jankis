"""Skills: folders in the vault reach the apps as real skills, as text and as a package."""

import asyncio
import base64
import hashlib
import io
import json
import shlex
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.skills import SkillsClientExtension

from jankis.agent_texts import UNPACK_COMMAND
from jankis.config import Mode, Settings
from jankis.server import create_server
from jankis.skills import PART_LENGTH, load_skills
from jankis.vault import ONE_LINE_LIMIT
from mcp_helpers import call

DESCRIPTION = "Write into a notebook. Use it for every page."
SCRIPT = "print('hello')\n"
PDF = b"%PDF-1.7\n\xff\xfe binary"


def skill_text(name: str, description: str = DESCRIPTION, body: str = "# How\nBe brief.") -> str:
    return f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n"


def write(path: Path, text: str) -> None:
    """As bytes: write_text would change the line ends on Windows."""
    path.write_bytes(text.encode("utf-8"))


@pytest.fixture
def vault_path(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    vault.mkdir()
    write(vault / "AGENTS.md", "# Rules\n")
    return vault


@pytest.fixture
def notebook(vault_path: Path) -> Path:
    """A skill with a script, a binary file and the files that must not be served."""
    folder = vault_path / "skills" / "notebook"
    for subfolder in ("scripts", "templates", ".git"):
        (folder / subfolder).mkdir(parents=True)
    write(folder / "SKILL.md", skill_text("notebook"))
    write(folder / "scripts" / "write.py", SCRIPT)
    (folder / "templates" / "a4.pdf").write_bytes(PDF)
    for left_out in (".DS_Store", "scripts/.DS_Store", ".git/config", "old.zip", "OLD2.ZIP"):
        write(folder / left_out, "junk")
    return folder


@pytest.fixture
def server(vault_path: Path) -> FastMCP:
    return create_server(Settings(mode=Mode.LOCAL, port=8000, vault_path=vault_path, github=None))


def real_skills(server: FastMCP) -> dict[str, dict[str, bytes]]:
    """Every skill with its files, loaded the way an app with skill support does it."""

    async def run() -> dict[str, dict[str, bytes]]:
        async with Client(server, extensions=[SkillsClientExtension()]) as client:
            entries = await client.list_skills()
            skills = [await client.read_skill(entry.uri) for entry in entries]
            return {skill.name: dict(skill.files) for skill in skills}

    return asyncio.run(run())


NOTEBOOK_FILES = {
    "SKILL.md": skill_text("notebook").encode(),
    "scripts/write.py": SCRIPT.encode(),
    "templates/a4.pdf": PDF,
}


# --- Three ways to load a skill ------------------------------------------------------------------


def test_apps_with_skill_support_get_real_skills(server: FastMCP, notebook: Path) -> None:
    assert real_skills(server) == {"notebook": NOTEBOOK_FILES}


@pytest.mark.parametrize("name", ["skills/notebook", "notebook"])
def test_the_text_comes_with_the_list_of_files(server: FastMCP, notebook: Path, name: str) -> None:
    header, files, text = call(server, "read_skill", skill=name).split("\n", 2)
    assert header == "notebook, part 1 of 1"
    assert files == (
        f"files: SKILL.md ({len(skill_text('notebook'))}), scripts/write.py ({len(SCRIPT)}), "
        "templates/a4.pdf (binary)"
    )
    assert text == f"\n=== SKILL.md ===\n{skill_text('notebook')}"


def test_other_text_files_can_be_read(server: FastMCP, notebook: Path) -> None:
    answer = call(server, "read_skill", skill="notebook", file="scripts/write.py")
    assert answer == f"notebook, part 1 of 1\n\n=== scripts/write.py ===\n{SCRIPT}"


def test_several_files_come_in_one_answer(server: FastMCP, notebook: Path) -> None:
    write(notebook / "style.md", "Blue titles.\n")
    answer = call(server, "read_skill", skill="notebook", file="style.md, scripts/write.py")
    assert answer == (
        "notebook, part 1 of 1\n\n=== style.md ===\nBlue titles.\n"
        f"\n\n=== scripts/write.py ===\n{SCRIPT}"
    )
    with pytest.raises(ToolError, match="has no text file 'none.md'"):
        call(server, "read_skill", skill="notebook", file="style.md,none.md")


def test_a_long_file_comes_in_parts_without_a_gap(server: FastMCP, notebook: Path) -> None:
    text = "".join(f"line {number}\n" for number in range(8_000))
    write(notebook / "long.md", text)
    answers = [
        call(server, "read_skill", skill="notebook", file="long.md", part=part) for part in (1, 2)
    ]
    assert answers[1].startswith("notebook, part 2 of 2\n\n")
    parts = [answer.split("\n\n", 1)[1] for answer in answers]
    assert len(parts[0]) == PART_LENGTH
    assert "".join(parts) == f"=== long.md ===\n{text}"


def test_the_package_unpacks_to_the_same_folder(server: FastMCP, notebook: Path) -> None:
    begin, *lines, end = call(server, "get_skill_package", skill="skills/notebook").split("\n")
    data = base64.b64decode("".join(lines))
    assert begin == f"BEGIN notebook.tar.gz sha256 {hashlib.sha256(data).hexdigest()}"
    assert end == "END notebook.tar.gz"
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        unpacked = {entry.name: tar.extractfile(entry).read() for entry in tar}
    assert unpacked == {f"notebook/{path}": content for path, content in NOTEBOOK_FILES.items()}


@pytest.mark.parametrize("save", [str, lambda text: json.dumps({"result": text})])
def test_the_unpack_command_works_on_a_saved_answer(
    server: FastMCP, notebook: Path, tmp_path: Path, save
) -> None:
    """Apps save the long answer as plain text or as JSON."""
    package = call(server, "get_skill_package", skill="notebook")
    write(tmp_path / "answer.txt", save(package))
    _python, *arguments, _file = shlex.split(UNPACK_COMMAND)
    subprocess.run([sys.executable, *arguments, "answer.txt"], cwd=tmp_path, check=True)
    folder = tmp_path / "notebook"
    unpacked = {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*.*")}
    assert unpacked == NOTEBOOK_FILES


# --- Nothing outside the skill ------------------------------------------------------------------


@pytest.mark.parametrize(
    "file",
    ["../../AGENTS.md", "/etc/passwd", ".DS_Store", "old.zip", "templates/a4.pdf", "none.md", ""],
)
def test_only_text_files_of_the_skill_can_be_read(
    server: FastMCP, notebook: Path, file: str
) -> None:
    with pytest.raises(ToolError, match="has no text file"):
        call(server, "read_skill", skill="notebook", file=file)


@pytest.mark.parametrize("tool", ["read_skill", "get_skill_package"])
@pytest.mark.parametrize("name", ["other", "..", "../vault", "skills", ""])
def test_unknown_skills_are_rejected_with_the_known_names(
    server: FastMCP, notebook: Path, tool: str, name: str
) -> None:
    with pytest.raises(ToolError, match="There is no skill .* Skills: notebook"):
        call(server, tool, skill=name)


@pytest.mark.parametrize("part", [0, 2, -1])
def test_a_part_that_does_not_exist_is_rejected(server: FastMCP, notebook: Path, part: int) -> None:
    with pytest.raises(ToolError, match="has 1 part"):
        call(server, "read_skill", skill="notebook", part=part)


def test_a_symlink_keeps_the_skill_from_loading(
    server: FastMCP, notebook: Path, tmp_path: Path
) -> None:
    write(tmp_path / "secret.txt", "outside")
    (notebook / "innocent.txt").symlink_to(tmp_path / "secret.txt")
    assert real_skills(server) == {}
    with pytest.raises(ToolError, match="cannot be loaded: it contains a symlink: innocent.txt"):
        call(server, "read_skill", skill="notebook")


def test_a_linked_skill_folder_is_not_loaded(vault_path: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    write(outside / "SKILL.md", skill_text("outside"))
    (vault_path / "skills").mkdir()
    (vault_path / "skills" / "outside").symlink_to(outside)
    assert "symlink" in load_skills(vault_path).broken["outside"]


# --- Map and links ------------------------------------------------------------------------------


def test_the_map_lists_skills_below_the_notes(server: FastMCP, notebook: Path) -> None:
    notes, skills = call(server, "get_graph").split("\n\n")
    assert notes.startswith("note | summary | relations")
    assert skills == f"skill | what it is for\nskills/notebook | {DESCRIPTION}"


def test_a_long_description_is_cut_in_the_map(server: FastMCP, notebook: Path) -> None:
    write(notebook / "SKILL.md", skill_text("notebook", description="word " * 200))
    line = call(server, "get_graph").splitlines()[-1]
    text = line.removeprefix("skills/notebook | ")
    assert text.endswith("word …")
    assert ONE_LINE_LIMIT - 10 < len(text) <= ONE_LINE_LIMIT


def test_links_to_skills_are_checked(server: FastMCP, notebook: Path) -> None:
    relations = [
        {"kind": "uses", "target": "skills/notebook"},
        {"kind": "uses", "target": "skills/gone"},
        {"kind": "part_of", "target": "notebook"},  # a note, not the skill of the same name
    ]
    call(server, "create_note", note="studies", title="S", summary="S", relations=relations)
    expected = "uses → skills/notebook, uses → skills/gone ⚠ missing, part_of → notebook ⚠ missing"
    assert expected in call(server, "get_graph")
    assert expected in call(server, "get_toc", note="studies")


# --- Changes and broken skills --------------------------------------------------------------------


def test_changes_on_disk_are_served_without_a_restart(server: FastMCP, notebook: Path) -> None:
    assert "Be brief." in call(server, "read_skill", skill="notebook")
    changed = skill_text("notebook", description="New purpose.", body="Be thorough.")
    write(notebook / "SKILL.md", changed)
    second = notebook.parent / "second"
    second.mkdir()
    write(second / "SKILL.md", skill_text("second"))

    assert "Be thorough." in call(server, "read_skill", skill="notebook")
    assert "skills/notebook | New purpose." in call(server, "get_graph")
    skills = real_skills(server)
    assert skills["notebook"]["SKILL.md"] == changed.encode()
    assert "second" in skills


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (None, "must contain SKILL.md"),
        ("No frontmatter", "must begin with YAML frontmatter"),
        (skill_text("other-name"), "the folder must be named like the skill, 'other-name'"),
        ("---\nname: broken\n---\n", "description must contain 1-1024 characters"),
    ],
)
def test_a_broken_skill_is_marked_and_the_others_still_load(
    vault_path: Path, notebook: Path, text: str | None, reason: str
) -> None:
    broken = vault_path / "skills" / "broken"
    broken.mkdir()
    if text is not None:
        write(broken / "SKILL.md", text)
    # A broken skill is there before the start: the server must start anyway.
    settings = Settings(mode=Mode.LOCAL, port=8000, vault_path=vault_path, github=None)
    server = create_server(settings)

    broken_line, notebook_line = call(server, "get_graph").splitlines()[-2:]
    assert broken_line.startswith("skills/broken | ⚠ cannot be loaded: ")
    assert reason in broken_line
    assert notebook_line.startswith("skills/notebook | Write")
    assert list(real_skills(server)) == ["notebook"]


def test_a_vault_without_skills_works(server: FastMCP) -> None:
    assert "skill |" not in call(server, "get_graph")
    assert real_skills(server) == {}
    with pytest.raises(ToolError, match="Skills: none"):
        call(server, "read_skill", skill="notebook")
