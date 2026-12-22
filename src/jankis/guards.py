"""Guards: keep every access inside the vault, protect read-only files, block sensitive data.

Every check raises `GuardError` with a message that is safe to show to the agent. Messages never
repeat the blocked content, so a secret is not echoed back into a chat.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# --- File names and paths ---------------------------------------------------------------------

CONSTITUTION_FILE = "AGENTS.md"
CHANGE_LOG_FILE = "log.md"
CONVENTIONS_FILE = "conventions.md"
PROPOSALS_FILE = "proposals.md"
AGENT_RULES_FILE = "agent-rules.md"
PROFILE_FILE = "00-me.md"
MISSIONS_FILE = "01-current-missions.md"
MAINTENANCE_FILE = "maintenance.md"
ARCHIVE_FOLDER = "_archive"
SKILLS_FOLDER = "skills"

# conventions is the agents' organizing manual and may change freely. A hard limit keeps it
# short: once it is full, rules can only be merged or sharpened, never piled up.
CONVENTIONS_LIMIT = 2000

# agent-rules goes out with every map, so it costs tokens in every chat that opens Jankis.
AGENT_RULES_LIMIT = 1500

SIZE_LIMITS = {CONVENTIONS_FILE: CONVENTIONS_LIMIT, AGENT_RULES_FILE: AGENT_RULES_LIMIT}

# Files the agents may read but never change. AGENTS.md is delivered to every agent as
# instructions, so a single poisoned line there would reach all of them. log.md is written by
# the server only, so it stays a trustworthy record of what changed. maintenance.md is the
# maintenance checklist that later agents follow, so a changed copy would mislead every run.
READ_ONLY_FILES = frozenset({CONSTITUTION_FILE, CHANGE_LOG_FILE, MAINTENANCE_FILE})

# Compared without case: on macOS and Windows 'agents.md' opens the same file as 'AGENTS.md'.
_READ_ONLY_NAMES = frozenset(file_name.casefold() for file_name in READ_ONLY_FILES)

# Files for the agents and the knowledge base itself. The daily cleanup skips them; agent-rules
# would look unused, because agents get it with the map and never open it.
SYSTEM_FILES = READ_ONLY_FILES | {CONVENTIONS_FILE, PROPOSALS_FILE, AGENT_RULES_FILE}

# The tool texts send every agent to these notes by name, so they must not disappear. Their
# sections and facts can still be archived.
BASE_FILES = frozenset(
    {PROFILE_FILE, MISSIONS_FILE, AGENT_RULES_FILE, CONVENTIONS_FILE, PROPOSALS_FILE}
)

# Flat vault: plain kebab-case file names, no folders. Example: "00-me.md", "clean-code.md".
_FILE_NAME_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\.md")
# How a note links to a skill: with its folder, so a note may have the same name.
_SKILL_LINK_PATTERN = re.compile(rf"{SKILLS_FOLDER}/[a-z0-9]+(?:-[a-z0-9]+)*")


class GuardError(Exception):
    """Raised when a request would break a safety rule of the vault."""


def note_file_name(name: str) -> str:
    """Agents may write a note name with or without '.md' ('coding' or 'coding.md').

    Links and the map use the short form, like Obsidian's [[coding]]; files use the long form.
    """
    name = name.strip()
    return name if name.endswith(".md") else f"{name}.md"


def short_note_name(name: str) -> str:
    """The counterpart of note_file_name: 'coding.md' -> 'coding', the way links are written."""
    return note_file_name(name).removesuffix(".md")


def resolve_vault_file(vault_root: Path, name: str) -> Path:
    """Turn a note name from an agent into a safe absolute path inside the vault.

    Only flat, kebab-case Markdown names (plus AGENTS.md) are accepted. This blocks path tricks
    like "../.env", absolute paths, hidden files and the archive folder in one simple rule.
    """
    file_name = note_file_name(name)
    if not _is_allowed_file_name(file_name):
        raise GuardError(
            f"'{name}' is not a valid note name. "
            "Use a flat kebab-case name like 'clean-code' (no folders)."
        )

    path = (vault_root / file_name).resolve()
    # Second line of defence: a symlink inside the vault must not point outside of it.
    if path.parent != vault_root.resolve():
        raise GuardError(f"'{name}' points outside the vault.")
    return path


def ensure_writable(name: str) -> None:
    """Reject changes to files that only the owner (or the server) may change."""
    # Normalize first, so 'AGENTS' or 'agents' cannot slip past the check for 'AGENTS.md'.
    if note_file_name(name).casefold() in _READ_ONLY_NAMES:
        raise GuardError(f"'{name}' is read-only for agents.")


def ensure_archivable(name: str) -> None:
    """Reject archiving a base note as a whole."""
    if note_file_name(name) in BASE_FILES:
        raise GuardError(
            f"'{short_note_name(name)}' is a base note and cannot be archived as a whole. "
            "Archive a section or a fact of it instead."
        )


def ensure_within_size_limit(name: str, text: str) -> None:
    """Reject a change that would make conventions or agent-rules longer than its limit."""
    limit = SIZE_LIMITS.get(note_file_name(name))
    if limit is not None and len(text) > limit:
        raise GuardError(
            f"Not saved: {short_note_name(name)} would have {len(text):,} characters, the limit "
            f"is {limit:,}. Consolidate first: merge or shorten rules, then write again."
        )


def is_note_name(name: str) -> bool:
    """True for a note name the way links write it ('coding'), with or without '.md'."""
    return _is_allowed_file_name(name if name.endswith(".md") else f"{name}.md")


def is_skill_link(target: str) -> bool:
    """True for a link to a skill, e.g. 'skills/goodnotes'."""
    return bool(_SKILL_LINK_PATTERN.fullmatch(target))


def _is_allowed_file_name(file_name: str) -> bool:
    return file_name == CONSTITUTION_FILE or bool(_FILE_NAME_PATTERN.fullmatch(file_name))


# --- Sensitive data ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SensitivePattern:
    """A kind of secret we never store, with an optional extra check against false alarms."""

    description: str
    regex: re.Pattern[str]
    is_real_match: Callable[[str], bool] = lambda _match: True


def _passes_luhn_check(candidate: str) -> bool:
    """Credit card numbers end with a checksum digit (Luhn). Random numbers usually fail it."""
    digits = [int(char) for char in candidate if char.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for position, digit in enumerate(reversed(digits)):
        if position % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _passes_iban_check(candidate: str) -> bool:
    """IBANs carry a mod-97 checksum. Checking it avoids blocking ordinary codes."""
    iban = candidate.replace(" ", "").upper()
    rearranged = iban[4:] + iban[:4]
    as_number = "".join(str(int(char, 36)) for char in rearranged)
    return int(as_number) % 97 == 1


# Like \b, but "_" counts as a border too, so a secret in Markdown emphasis ("_sk-..._") is found.
_START = r"(?<![A-Za-z0-9])"
_END = r"(?![A-Za-z0-9])"
# Between a name and its value: spaces and Markdown in any order, as in "**Password:** x" or
# "`pin`: x". Possessive (*+), so a long run of these characters cannot slow the check down.
_GAP = r"[\s*_`\"']*+"

SENSITIVE_PATTERNS: tuple[SensitivePattern, ...] = (
    SensitivePattern(
        "a private key",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY"),  # also PGP's "PRIVATE KEY BLOCK"
    ),
    SensitivePattern(
        "an API key or access token",
        re.compile(
            rf"{_START}(?:"
            r"sk-[A-Za-z0-9_-]{20,}"  # OpenAI / Anthropic style
            r"|gh[pousr]_[A-Za-z0-9]{30,}"  # GitHub tokens
            r"|github_pat_[A-Za-z0-9_]{20,}"  # GitHub fine-grained tokens
            r"|AKIA[0-9A-Z]{16}"  # AWS access key
            r"|AIza[0-9A-Za-z_-]{35}"  # Google API key
            r"|xox[abprs]-[A-Za-z0-9-]{10,}"  # Slack tokens
            # JWT; it must start a word, or a long run like "eyJ-eyJ-..." would be slow to check
            r"|(?<![_-])eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
            r"|tskey-[a-z]+-[A-Za-z0-9-]{16,}"  # Tailscale auth and API keys
            r"|glpat-[A-Za-z0-9_-]{20,}"  # GitLab tokens
            r"|hf_[A-Za-z0-9]{30,}"  # Hugging Face tokens
            r"|[rs]k_(?:live|test)_[A-Za-z0-9]{16,}"  # Stripe keys
            r"|AGE-SECRET-KEY-1[0-9A-Z]{50,}"  # age encryption keys
            r")"
        ),
    ),
    SensitivePattern(
        "a password or PIN",
        re.compile(
            rf"(?i){_START}(?:password|passwort|passwd|pwd|kennwort|pin)"
            rf"{_GAP}[:=]{_GAP}[^\s*_`\"']+"
        ),
    ),
    SensitivePattern(
        "a secret value",
        # Requires a long value, so notes like "context token: 1M" are not blocked.
        re.compile(
            rf"(?i){_START}(?:api[_ -]?key|secret|token){_GAP}[:=]{_GAP}"
            r"[A-Za-z0-9_\-+/=.]{16,}"
        ),
    ),
    SensitivePattern(
        "an IBAN",
        re.compile(_START + r"[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?" + _END),
        _passes_iban_check,
    ),
    SensitivePattern(
        "a payment card number",
        re.compile(_START + r"(?:\d[ -]?){12,18}\d" + _END),
        _passes_luhn_check,
    ),
)


def find_sensitive_data(text: str) -> list[str]:
    """Return a description for every kind of sensitive data found in the text."""
    found = []
    for pattern in SENSITIVE_PATTERNS:
        if any(pattern.is_real_match(match.group()) for match in pattern.regex.finditer(text)):
            found.append(pattern.description)
    return found


def ensure_no_sensitive_data(text: str) -> None:
    """Reject text that looks like it contains secrets, bank or card data."""
    found = find_sensitive_data(text)
    if found:
        raise GuardError(
            "Not saved: the text seems to contain " + ", ".join(found) + ". "
            "Sensitive data (passwords, keys, bank and card data) is never stored in the "
            "knowledge base."
        )
