"""Maintenance: the daily cleanup of the vault. Fixed rules, no AI.

It archives expired facts and old days of log.md, and reports what needs a decision in log.md
(section "Maintenance report"): sections nobody has used for a long time and invalid dates. It
never deletes anything.

It runs inside the server on purpose: the vault's write lock only works within one process.
"""

import logging
import threading
import time
from datetime import date, timedelta

from jankis.guards import PROFILE_FILE, SYSTEM_FILES, short_note_name
from jankis.markdown import (
    GRAPH_CONNECTIONS,
    Note,
    Section,
    has_invalid_expiry_date,
    newest_added_date,
    parse_date,
)
from jankis.vault import Vault

logger = logging.getLogger(__name__)

_SECONDS_PER_DAY = 24 * 60 * 60
_NOTHING_TO_REPORT = "Nothing to report."

# Days of log.md that stay in the note: enough for a maintenance run to see what changed since
# the last one. Older days move to the archive; Git keeps everything anyway.
LOG_DAYS_KEPT = 90


def start_daily_cleanup(vault: Vault, stale_after_days: int) -> None:
    """Clean up now and then once a day, in the background, as long as the server runs."""
    threading.Thread(target=_run_daily, args=(vault, stale_after_days), daemon=True).start()


def _run_daily(vault: Vault, stale_after_days: int) -> None:
    while True:
        try:
            clean_up(vault, stale_after_days)
        except Exception:  # one bad note must not end the cleanup for good
            logger.exception("The daily cleanup failed. It tries again tomorrow.")
        time.sleep(_SECONDS_PER_DAY)


def clean_up(vault: Vault, stale_after_days: int) -> None:
    """Archive expired facts and old days of the log, then report unused sections and invalid
    dates."""
    for name in _user_notes(vault):
        vault.archive_expired(name)
    vault.archive_old_log_days(LOG_DAYS_KEPT)
    vault.write_report(build_report(vault, stale_after_days))


def build_report(vault: Vault, stale_after_days: int) -> str:
    """What an agent should look at in the next maintenance run."""
    stale_before = vault.today() - timedelta(days=stale_after_days)
    last_reads = vault.access_log.last_reads()
    stale: list[str] = []
    invalid: list[str] = []

    for name in _user_notes(vault):
        note = vault.read_note(name)
        for section in note.sections:
            if section.heading == GRAPH_CONNECTIONS or not section.body:
                continue
            target = f"{short_note_name(name)}#{section.heading}"
            if has_invalid_expiry_date(section.body):
                invalid.append(f"- {target}")
            last_read = last_reads.get(f"{name}#{section.heading}", "")
            last_used = _last_used(note, section, last_read)
            if name != PROFILE_FILE and last_used and last_used <= stale_before:
                stale.append(f"- {target} (last used {last_used.isoformat()})")

    blocks = []
    if stale:
        blocks.append("\n".join([f"Not used for {stale_after_days} days or more:", *stale]))
    if invalid:
        blocks.append("\n".join(["Invalid [expires] dates:", *invalid]))
    return "\n\n".join(blocks) or _NOTHING_TO_REPORT


def _user_notes(vault: Vault) -> list[str]:
    return [name for name in vault.note_names() if name not in SYSTEM_FILES]


def _last_used(note: Note, section: Section, last_read: str) -> date | None:
    """The last time a section was read or got a new fact. Without both, the date of the note."""
    dates = [parse_date(last_read), newest_added_date(section.body)]
    known = [day for day in dates if day]
    return max(known) if known else parse_date(note.frontmatter.get("updated", ""))
