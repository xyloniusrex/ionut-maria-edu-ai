"""The batch diagram subagent: one call that decides, for every slide of a
finished outline at once, which slides get a picture.

This is the *single-call* path — what runs when the multi-agent pipeline
is switched off (Settings -> Agenți), and what the harness did for every
deck before per-slide agents existed. It is kept working, not kept for
history: one call for seven slides is several times cheaper and faster
than one call per slide, which is the right trade when NVIDIA is
rate-limiting, when a teacher wants a deck in twenty seconds, or when the
pipeline is deliberately off.

Its weakness is exactly the one the per-slide version fixes: the choice
for every slide is made in one breath, from the outline text, with the
model's attention split across all of them — so it picks fewer and
blander diagrams. See `slide_agents._visual` for the per-slide subagent
that replaces it when the pipeline is on.

Template rules, the tool schema and the render step are shared with every
other visual caller (`visual_prompts`); which model runs this call is the
"slide_visual" agent role, as for the per-slide one.

Fully best-effort: never raises. A failure anywhere — the call, one
slide's spec, one slide's sandboxed render — just means that slide gets no
diagram.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from . import agents, settings_store, visual_prompts
from . import pptx_theme as theme_mod
from .agents import AgentError
from .subjects import ResolvedSubject, resolve as resolve_subject

logger = logging.getLogger(__name__)

ROLE = "slide_visual"

_SYSTEM = "Răspunzi STRICT conform schemei cerute (apelând funcția dată), fără text în plus."


def _prompt(outline: dict, allowed) -> str:
    lines = [
        "Pentru fiecare slide de mai jos, decide dacă o diagramă l-ar ajuta pe un elev să "
        "înțeleagă mai bine conținutul, sau dacă textul e deja suficient de clar fără una.",
        "",
        "Pentru FIECARE slide, alege UNUL dintre șabloane:",
        visual_prompts.rules_block(allowed),
        "",
        "Completează și „title” (titlul diagramei, scurt) când alegi un șablon diferit de „none”.",
        "",
        "Slide-urile prezentării:",
    ]
    for i, item in enumerate(outline.get("slides", [])):
        heading = item.get("heading", "")
        bullets = " / ".join(item.get("bullets", []))
        lines.append(f"{i}. {heading} — {bullets}")
    return "\n".join(lines)


def _free_description(entry: dict, slide: dict) -> str:
    """What the free drawer is asked to draw: the subagent's own
    description when it wrote one, plus the slide's heading and bullets as
    context — a description alone can be too terse to draw from, and the
    slide text is what the picture has to match."""
    description = str(entry.get("description") or "").strip()
    heading = slide.get("heading", "")
    bullets = "\n".join(f"- {b}" for b in slide.get("bullets", []))
    parts = [description] if description else []
    parts.append(f"Slide-ul se numește „{heading}” și conține:\n{bullets}")
    return "\n\n".join(parts)


async def generate_diagrams(
    outline: dict,
    *,
    subject: Optional[ResolvedSubject] = None,
    main_model: str = "",
    deck: Optional[dict] = None,
    trace: agents.Trace = agents.NULL_TRACE,
) -> List[Optional[bytes]]:
    """Returns a list the same length as `outline["slides"]`: each entry is
    either the slide's diagram PNG bytes, or None (no diagram chosen for
    that slide, or something about it failed)."""
    slides = outline.get("slides", [])
    results: List[Optional[bytes]] = [None] * len(slides)
    if not slides:
        return results

    if not agents.resolve(ROLE, main_model).enabled:
        return results

    subject = subject or resolve_subject(None, outline.get("title", ""))
    allowed = visual_prompts.allowed_templates(
        subject.visual_templates, settings_store.free_drawing_enabled()
    )
    if not allowed:
        return results

    batch_trace = trace.child("diagrams", "Subagent de diagrame (toate slide-urile)")
    tool = visual_prompts.tool_schema(
        "trimite_diagrame",
        "Pentru fiecare slide din listă, alege dacă i se potrivește o diagramă.",
        allowed,
        per_slide=True,
    )
    try:
        data = await agents.call_json(
            ROLE,
            _SYSTEM,
            _prompt(outline, allowed),
            main_model=main_model,
            tool=tool,
            trace=batch_trace,
            step="visual",
        )
    except AgentError:
        logger.warning("diagram subagent call failed", exc_info=True)
        return results

    raw_diagrams = data.get("diagrams")
    if not isinstance(raw_diagrams, list):
        logger.warning("diagram subagent returned no list")
        return results

    headings = " ".join(item.get("heading", "") for item in slides)
    colors = theme_mod.theme_colors_dict(
        outline.get("title", ""), outline.get("subtitle", ""), headings, deck=deck
    )

    for entry in raw_diagrams:
        if not isinstance(entry, dict):
            continue
        template = entry.get("template")
        if not template or template == "none" or template not in allowed:
            continue
        try:
            idx = int(entry.get("slide_index", -1))
        except (TypeError, ValueError):
            continue
        if not (0 <= idx < len(slides)) or results[idx] is not None:
            continue
        free_description = _free_description(entry, slides[idx]) if template == "free" else ""
        batch_trace.event("draw", "start", detail=f"slide {idx + 1}: {template}")
        png = await visual_prompts.render(
            entry, colors, free_description=free_description, trace=batch_trace, main_model=main_model
        )
        batch_trace.event("draw", "ok" if png else "fail", detail=f"slide {idx + 1}: {template}")
        results[idx] = png

    return results
