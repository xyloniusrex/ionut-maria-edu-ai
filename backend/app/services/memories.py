"""Saved memories: short facts about this teacher's class that every
generation should take into account.

The free-text style prompt (Settings -> "Prompt personalizat") is one long
string, edited as a whole, applied to everything. That works for a tone
("scrie cu emoji") and fails for the things teachers actually need
remembered, which are many, small, and each true only sometimes:

    "Clasa a III-a B are 24 de elevi, dintre care 3 cu CES."
    "La matematică folosim metoda cu bețișoare, nu cu degetele."
    "Nu folosi exemple cu animale de companie — un copil a pierdut câinele."
    "La engleză, copiii au învățat deja culorile și numerele până la 10."

So a memory is its own record: one sentence, with a scope (all subjects or
one, all grades or some, all content types or some), and a switch. They are
assembled into one prompt block for the generation they apply to, under the
safety/pedagogy base prompt — memories can add context, never remove a
rule, and they are capped in count and length so a long list cannot crowd
out the actual request.

Stored in the "memories" section of the same settings.json as everything
else (see `settings_store`), as `{"items": [...]}` — a list, written whole,
because every mutation here is a list operation (add one, flip one off,
delete one) rather than a field patch.
"""

from __future__ import annotations

import time
import uuid
from typing import Dict, List, Optional, Sequence

from . import settings_store

# A memory is a sentence, not a document: a teacher who needs more than
# this is describing a style, which the custom style prompt already
# covers. Truncated rather than rejected, so nothing is ever lost on save.
MAX_TEXT_LEN = 400

# How many memories may reach one prompt. Every one of them competes with
# the actual request for the model's attention, and past ~12 short facts a
# model starts quietly dropping some — better to use the most recent ones
# and say so in the UI than to send 50 and pretend they all landed.
DEFAULT_MAX_IN_PROMPT = 12

MAX_ITEMS = 200


def _now() -> int:
    return int(time.time())


def _coerce_grades(value) -> List[int]:
    """The grades a memory applies to; an empty list means "all". Anything
    outside 0-4 is dropped rather than rejected."""
    if not isinstance(value, (list, tuple)):
        return []
    grades = []
    for item in value:
        try:
            grade = int(item)
        except (TypeError, ValueError):
            continue
        if 0 <= grade <= 4 and grade not in grades:
            grades.append(grade)
    return sorted(grades)


def _coerce_skills(value) -> List[str]:
    """The content types a memory applies to (skill ids); empty = all.
    Not validated against the registry on purpose: a memory written while
    a skill existed shouldn't vanish if that skill is renamed, it just
    stops matching."""
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item).strip() for item in value if str(item).strip()][:12]


def _coerce_item(raw: dict) -> Optional[dict]:
    if not isinstance(raw, dict):
        return None
    text = str(raw.get("text") or "").strip()
    if not text:
        return None
    return {
        "id": str(raw.get("id") or uuid.uuid4().hex[:12]),
        "text": text[:MAX_TEXT_LEN],
        "subject": str(raw.get("subject") or "").strip(),
        "grades": _coerce_grades(raw.get("grades")),
        "skills": _coerce_skills(raw.get("skills")),
        "enabled": raw.get("enabled", True) is not False,
        "created_at": int(raw.get("created_at") or _now()),
        "updated_at": int(raw.get("updated_at") or raw.get("created_at") or _now()),
    }


def _section() -> dict:
    return settings_store.get_section("memories")


def settings() -> dict:
    """The memories section's own switches (not the memories themselves)."""
    section = _section()
    try:
        max_in_prompt = int(section.get("max_in_prompt") or DEFAULT_MAX_IN_PROMPT)
    except (TypeError, ValueError):
        max_in_prompt = DEFAULT_MAX_IN_PROMPT
    return {
        "enabled": section.get("enabled", True) is not False,
        "max_in_prompt": max(1, min(40, max_in_prompt)),
    }


def update_settings(patch: dict) -> dict:
    allowed = {}
    if "enabled" in patch:
        allowed["enabled"] = bool(patch["enabled"])
    if "max_in_prompt" in patch:
        try:
            allowed["max_in_prompt"] = max(1, min(40, int(patch["max_in_prompt"])))
        except (TypeError, ValueError):
            pass
    if allowed:
        settings_store.update_section("memories", allowed)
    return settings()


def all_memories() -> List[dict]:
    """Every stored memory, newest first, each already coerced — so a
    hand-edited settings.json yields a usable list or an empty one, never
    a crash mid-generation."""
    raw = _section().get("items")
    items = [_coerce_item(entry) for entry in raw] if isinstance(raw, list) else []
    return sorted([item for item in items if item], key=lambda m: m["updated_at"], reverse=True)


def _save(items: Sequence[dict]) -> None:
    settings_store.update_section("memories", {"items": list(items)[:MAX_ITEMS]})


def add(text: str, subject: str = "", grades=None, skills=None) -> dict:
    item = _coerce_item(
        {"text": text, "subject": subject, "grades": grades or [], "skills": skills or [], "enabled": True}
    )
    if item is None:
        raise ValueError("O memorie are nevoie de un text.")
    items = all_memories()
    _save([item] + items)
    return item


def update(memory_id: str, patch: dict) -> dict:
    items = all_memories()
    for index, item in enumerate(items):
        if item["id"] != memory_id:
            continue
        merged = {**item, **{k: v for k, v in patch.items() if k in item}, "updated_at": _now()}
        coerced = _coerce_item(merged)
        if coerced is None:
            raise ValueError("O memorie are nevoie de un text.")
        coerced["id"] = memory_id
        items[index] = coerced
        _save(items)
        return coerced
    raise KeyError(memory_id)


def delete(memory_id: str) -> None:
    items = all_memories()
    remaining = [item for item in items if item["id"] != memory_id]
    if len(remaining) == len(items):
        raise KeyError(memory_id)
    _save(remaining)


def matching(subject_id: str = "", grade: Optional[int] = None, skill_id: str = "") -> List[dict]:
    """The enabled memories that apply to one generation, newest first and
    already capped to `max_in_prompt`. A memory with an empty scope field
    matches everything for that dimension."""
    config = settings()
    if not config["enabled"]:
        return []
    limit = config["max_in_prompt"]
    picked = []
    for item in all_memories():
        if not item["enabled"]:
            continue
        if item["subject"] and subject_id and item["subject"] != subject_id:
            continue
        if item["subject"] and not subject_id:
            continue
        if item["grades"] and grade is not None and grade not in item["grades"]:
            continue
        if item["skills"] and skill_id and skill_id not in item["skills"]:
            continue
        picked.append(item)
        if len(picked) >= limit:
            break
    return picked


def prompt_block(subject_id: str = "", grade: Optional[int] = None, skill_id: str = "") -> str:
    """The prompt text for the memories that apply, or "" when none do."""
    items = matching(subject_id, grade, skill_id)
    if not items:
        return ""
    lines = [f"- {item['text']}" for item in items]
    return "\n".join(lines)


def stats(subject_id: str = "", grade: Optional[int] = None) -> dict:
    """Counts for the UI: how many memories exist, how many are on, and how
    many would actually reach the prompt for the current selection."""
    items = all_memories()
    # "enabled_count", not "enabled": the section's own `enabled` switch
    # is spread in below, and a count and a boolean cannot share a key.
    return {
        "total": len(items),
        "enabled_count": sum(1 for item in items if item["enabled"]),
        "applying": len(matching(subject_id, grade)),
        **settings(),
    }
