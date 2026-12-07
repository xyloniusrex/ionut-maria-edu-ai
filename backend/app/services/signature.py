"""Who made this material — stamped on what the harness produces.

Deliberately not part of the `deck` section: a name is not a look. The
same teacher signs a .pptx, a lesson and a quiz, and a school that hands
this app to twelve teachers changes the name twelve times while the house
style stays shared. Keeping it separate is also what lets the two
"should this be signed?" switches be per output kind — a deck shown to a
class wants a credit line, a worksheet the children write on usually
doesn't.

Formatting lives here rather than in `pptx_builder` and the prose skills
because all three need the same answer: the prefix, the professional
title and the name belong on one line in that order, and the school,
when there is one, on the next.
"""

from __future__ import annotations

from typing import List

from . import settings_store


def _settings() -> dict:
    return settings_store.get_author_settings()


def display_name() -> str:
    """The name alone, with the professional title in front of it when one
    is set — what goes into the .pptx's own Author property, where a
    second line has nowhere to go."""
    author = _settings()
    parts = [author["title"].strip(), author["name"].strip()]
    return " ".join(part for part in parts if part)


def lines() -> List[str]:
    """The signature as rendered lines, longest-lived first. Empty when
    there is no name to sign with — every caller treats an empty list as
    "draw nothing", so an unconfigured install looks exactly as it did
    before this existed."""
    author = _settings()
    name = display_name()
    if not name:
        return []
    prefix = author["prefix"].strip()
    first = f"{prefix} {name}" if prefix else name
    school = author["school"].strip()
    return [first, school] if school else [first]


def deck_lines() -> List[str]:
    """The signature for a .pptx, or nothing when decks are unsigned."""
    return lines() if _settings()["sign_decks"] else []


def markdown_block() -> str:
    """The signature appended to a Markdown artifact (lecție, poveste), as
    a horizontal rule and one italic line — a shape that renders as a
    footer in every Markdown viewer and reads as plain text in none of
    them badly.

    Returns "" when prose is unsigned, so callers can concatenate
    unconditionally."""
    if not _settings()["sign_texts"]:
        return ""
    signature = lines()
    if not signature:
        return ""
    return "\n\n---\n\n*" + " · ".join(signature) + "*\n"


def with_markdown_signature(text: str) -> str:
    """`text` plus its signature, added at most once.

    The idempotence matters: a teacher edits a signed lesson and saves it
    again, and the text being saved already ends with the block. Matching
    on the rendered block itself (not a marker comment) keeps the saved
    file plain Markdown with nothing machine-readable hidden in it."""
    block = markdown_block()
    if not block or block.strip() in text:
        return text
    return text.rstrip() + block
