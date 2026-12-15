"""Notes are split into frontmatter, preamble and sections, and put back together unchanged."""

import time
from collections.abc import Callable
from datetime import date

import pytest

from jankis.markdown import (
    Relation,
    add_missing_dates,
    contains_section_heading,
    fact_positions,
    first_line,
    has_invalid_expiry_date,
    newest_added_date,
    parse_note,
    render_note,
    section_hash,
    split_expired,
    split_fact,
)

EXAMPLE = """---
summary: Python preferences and tooling
created: '2026-11-21'
updated: '2026-11-24'
---
# Python

## Graph connections
- part_of:: [[coding]]
- prefers_over:: [[java]]

## Tooling
- Uses uv for projects [added: 2026-11-21]

### Details
- Pins Python 3.12 [added: 2026-11-21]

## Style
```python
## not a heading inside code
```
"""


def test_parses_frontmatter_preamble_and_sections() -> None:
    note = parse_note(EXAMPLE)
    assert note.frontmatter == {
        "summary": "Python preferences and tooling",
        "created": "2026-11-21",
        "updated": "2026-11-24",
    }
    assert note.preamble == "# Python"
    headings = [section.heading for section in note.sections]
    assert headings == ["Graph connections", "Tooling", "Style"]


def test_sub_headings_belong_to_their_section() -> None:
    tooling = parse_note(EXAMPLE).find_section("Tooling")
    assert tooling is not None
    assert "### Details" in tooling.body


def test_headings_inside_code_blocks_are_ignored() -> None:
    style = parse_note(EXAMPLE).find_section("Style")
    assert style is not None
    assert "## not a heading inside code" in style.body


def test_relations_are_read_from_graph_connections() -> None:
    assert parse_note(EXAMPLE).relations == [
        Relation(kind="part_of", target="coding"),
        Relation(kind="prefers_over", target="java"),
    ]


def test_render_gives_back_the_same_note() -> None:
    assert render_note(parse_note(EXAMPLE)) == EXAMPLE


def test_long_summary_stays_on_one_line() -> None:
    summary = "A long summary that is clearly longer than eighty characters, so it would be wrapped"
    note = parse_note(f"---\nsummary: {summary}\n---\n# T\n")
    assert f"summary: {summary}\n" in render_note(note)


def test_dates_stay_plain_text_even_without_quotes() -> None:
    note = parse_note("---\ncreated: 2026-11-21\n---\n# T\n")
    assert note.frontmatter["created"] == "2026-11-21"


def test_hash_changes_when_text_changes() -> None:
    assert section_hash("a") == section_hash("a")
    assert section_hash("a") != section_hash("b")


def test_missing_dates_are_added_only_to_new_facts() -> None:
    body = "- new fact\n- old fact [added: 2026-01-01]\n- part_of:: [[coding]]\nplain text"
    assert add_missing_dates(body, date(2026, 11, 21)) == (
        "- new fact [added: 2026-11-21]\n"
        "- old fact [added: 2026-01-01]\n"
        "- part_of:: [[coding]]\n"
        "plain text"
    )


def test_code_blocks_get_no_dates() -> None:
    body = "```text\n- an example list\n```\n- new fact"
    assert add_missing_dates(body, date(2026, 11, 21)) == (
        "```text\n- an example list\n```\n- new fact [added: 2026-11-21]"
    )


def test_first_line_is_shortened() -> None:
    assert first_line("\n\n- short") == "- short"
    long_line = "x" * 200
    assert len(first_line(long_line)) == 80


def test_a_fact_is_found_by_a_part_of_its_list_line() -> None:
    body = "- Go web app [expires: 2027-06-30]\n```text\n- Go in a code block\n```\n- Deep learning"
    assert fact_positions(body, "Go web") == [0]
    assert fact_positions(body, "Go") == [0]  # never inside a code block
    assert fact_positions(body, "- Deep learning") == [4]
    assert fact_positions(body, "Rust") == []


def test_a_fact_takes_its_indented_lines_along_and_leaves_its_parent() -> None:
    body = "- Keep\n- Thesis\n  - Register\n    - Form A\n  - Write\n- Keep too"
    assert split_fact(body, 2) == (
        "- Keep\n- Thesis\n  - Write\n- Keep too",
        "  - Register\n    - Form A",
    )


def test_detects_section_headings_in_new_text() -> None:
    assert contains_section_heading("text\n## New section")
    assert not contains_section_heading("text\n### Sub heading")


@pytest.mark.parametrize(
    ("check", "text"),
    [
        (contains_section_heading, "## a" + " " * 100_000 + "x"),
        (parse_note, "## a" + " " * 100_000 + "x"),
        (newest_added_date, "- a [added:" + " " * 100_000 + "x"),
        (newest_added_date, "[added:" * 15_000),
        (has_invalid_expiry_date, "- a [expires:" + " " * 100_000 + "x"),
        (lambda text: split_expired(text, date(2026, 11, 21)), "[expires:" * 11_000),
    ],
)
def test_odd_long_lines_are_read_quickly(check: Callable[[str], object], text: str) -> None:
    started = time.perf_counter()
    check(text)
    assert time.perf_counter() - started < 1  # takes milliseconds; a slow pattern takes seconds
