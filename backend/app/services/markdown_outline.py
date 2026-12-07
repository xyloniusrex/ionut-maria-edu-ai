"""Parses the Markdown document the `prezentare` skill asks the model for
into the same {title, subtitle, slides:[{heading, bullets, notes}]} shape
`pptx_builder` has always consumed — and splits one bullet's text into
bold/italic/plain runs for rendering as real formatted text.

Free-form Markdown instead of a forced JSON tool-call is deliberate: a
model asked to fill a rigid JSON schema tends to pad it with generic,
sometimes incoherent filler; asked to just write a Markdown outline, it
writes far more naturally — and Markdown gives it a way to mark emphasis
(**bold**) that a flat bullet string can't.
"""

from __future__ import annotations

import json
import re
from typing import List, Tuple

_HEADING1_RE = re.compile(r"^#\s+(.+)$")
_HEADING2_RE = re.compile(r"^##\s+(.+)$")
_BULLET_RE = re.compile(r"^[-*]\s+(.+)$")
_NOTE_RE = re.compile(r"^>\s?(.+)$")
_INLINE_RE = re.compile(r"\*\*(.+?)\*\*|\*(.+?)\*|_(.+?)_")


def _strip_fence(text: str) -> str:
    """Tolerates a stray ```markdown fence the model may add despite being
    told not to (same defensive move as `json_extract.extract_json`)."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        parts = cleaned.split("```")
        if len(parts) >= 3:
            cleaned = parts[1]
            if cleaned.startswith("markdown"):
                cleaned = cleaned[len("markdown"):]
    return cleaned.strip()


def extract_markdown(raw_text: str) -> str:
    """Normalizes the two shapes `prezentare`'s raw model output can take
    into a plain Markdown string:

    - a forced tool-call's JSON arguments, `{"markdown": "..."}` — used
      for models `services/catalog.py` has verified tool-capable, since
      forcing a tool call empirically keeps a reasoning model from
      spiraling indefinitely in free-text "thinking" instead of ever
      answering (see the skill's `max_tokens` comment);
    - the Markdown document written directly — every other model, via
      the plain free-text path `_finalize` has always handled.

    A bare Markdown document won't parse as the `{"markdown": ...}` shape
    (no reason for it to contain a brace pair that happens to be valid
    JSON with that key), so trying the tool-call shape first and falling
    back to the raw text is safe either way."""
    cleaned = _strip_fence(raw_text)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
        except ValueError:
            parsed = None
        if isinstance(parsed, dict) and isinstance(parsed.get("markdown"), str):
            return parsed["markdown"]
    return cleaned


# Markdown syntax that only means something at the start of a *document*
# line: heading markers and list markers.
_LEADING_MARKS_RE = re.compile(r"^(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+)+")


def clean_heading(text) -> str:
    """A heading as a model handed it over, with Markdown syntax it had no
    business including stripped off.

    Measured in a real deck: a slide writer returned the JSON string
    "## Creioanele noastre prietenoase" for its `heading` field. The "##"
    belongs to the Markdown document the *plan* is written in; the writer
    was filling a structured field, where it means nothing — and it went
    into the .pptx verbatim, as a visible "## " on the slide. Cheap to
    strip, and there is no legitimate heading that starts with one."""
    cleaned = _LEADING_MARKS_RE.sub("", str(text or "").strip())
    return " ".join(cleaned.split())


def extract_outline(text: str) -> dict:
    """Parses a Markdown document shaped like:

        # Title
        Subtitle line
        ## Slide heading
        - bullet
        - bullet with **bold**
        > teacher note

    into {"title", "subtitle", "slides": [{"heading", "bullets", "notes"}]}.
    Raises ValueError if no title or no slides were found (caught by the
    skill and turned into a HarnessError)."""
    # splitlines() (not split("\n")) deliberately: a model occasionally
    # emits a bare "\r" with no "\n" between two bullets instead of a
    # real line break — splitting on "\n" alone then leaves that "\r"
    # embedded in one merged bullet's text, which python-pptx/OOXML
    # serializes as the literal visible string "_x000D_".
    lines = _strip_fence(text).splitlines()

    title = None
    subtitle = ""
    slides: List[dict] = []
    current = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        heading2 = _HEADING2_RE.match(line)
        if heading2:
            if current is not None:
                slides.append(current)
            current = {"heading": heading2.group(1).strip(), "bullets": [], "notes": ""}
            continue

        if title is None:
            heading1 = _HEADING1_RE.match(line)
            if heading1:
                title = heading1.group(1).strip()
                continue

        bullet = _BULLET_RE.match(line)
        if bullet:
            if current is not None:
                current["bullets"].append(bullet.group(1).strip())
            continue

        note = _NOTE_RE.match(line)
        if note:
            if current is not None:
                addition = note.group(1).strip()
                current["notes"] = f"{current['notes']} {addition}".strip() if current["notes"] else addition
            continue

        # Any other non-empty line before the first slide, after the
        # title, is treated as the subtitle (first one wins).
        if title is not None and current is None and not subtitle:
            subtitle = line.strip("*_ ")

    if current is not None:
        slides.append(current)

    if not title or not slides:
        raise ValueError("Răspunsul modelului nu conține o structură Markdown validă (titlu + slide-uri).")

    return {"title": title, "subtitle": subtitle, "slides": slides}


def parse_inline(text: str) -> List[Tuple[str, bool, bool]]:
    """Splits `text` on **bold** / *italic* / _italic_ markers into
    (segment, is_bold, is_italic) runs, in order, with the markers
    themselves stripped — the plain-text segments between/around matches
    keep their original formatting (False, False)."""
    runs: List[Tuple[str, bool, bool]] = []
    pos = 0
    for m in _INLINE_RE.finditer(text):
        if m.start() > pos:
            runs.append((text[pos : m.start()], False, False))
        if m.group(1) is not None:
            runs.append((m.group(1), True, False))
        else:
            runs.append((m.group(2) or m.group(3) or "", False, True))
        pos = m.end()
    if pos < len(text):
        runs.append((text[pos:], False, False))
    return runs or [(text, False, False)]


def plain_text(text: str) -> str:
    """`text` with its inline **bold**/*italic* markers removed — what the
    reader actually sees. Measuring a bullet for fit (see
    `services/text_fit.py`) has to be done on this, not the raw string:
    the four asterisks in "**apa**" are never drawn, and counting them
    would shrink a slide that fits perfectly well."""
    return "".join(segment for segment, _bold, _italic in parse_inline(text))
