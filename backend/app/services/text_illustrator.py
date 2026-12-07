"""A narrow subagent that decides whether a `lectie`/`poveste` text wants
one illustration, and if so which template and with what content.

The per-text counterpart of `slide_agents`' per-slide visual subagent, and
now built from the same two pieces: the shared template vocabulary in
`visual_prompts` (the rules, the tool schema, the render step) and the
`text_illustrator` agent role in `agents` (which model, how hot, on or
off). The ~90 lines of template instructions this module used to carry in
its own prompt were a near-copy of `diagram_subagent`'s; they now live in
exactly one place, which is also what makes the subject allowlist apply
here as well — a music lesson is no longer offered the map of Romania.

Fully best-effort: never raises. A failure anywhere means the text gets no
illustration, which it survives.
"""

from __future__ import annotations

import logging
from typing import Optional

from . import agents, python_sandbox, settings_store, visual_prompts
from . import pptx_theme as theme_mod
from .agents import AgentError
from .subjects import ResolvedSubject, resolve as resolve_subject

logger = logging.getLogger(__name__)

ROLE = "text_illustrator"

_SYSTEM = "Răspunzi STRICT conform schemei cerute (apelând funcția dată), fără text în plus."


def _prompt(text: str, allowed, unit: str) -> str:
    return (
        f"Citește textul de mai jos (o lecție sau o poveste pentru elevi din clasele primare) și "
        f"decide dacă O SINGURĂ diagramă ilustrativă l-ar ajuta pe un elev să înțeleagă mai bine "
        f"conținutul, sau dacă textul e deja suficient de clar fără una.\n\n"
        "Alege UNUL dintre șabloane:\n"
        f"{visual_prompts.rules_block(allowed, unit=unit)}\n\n"
        'Completează și "title" (titlul diagramei, scurt) când alegi un șablon diferit de "none".\n\n'
        f"Textul:\n{text}"
    )


async def generate_illustration(
    text: str,
    *,
    subject: Optional[ResolvedSubject] = None,
    main_model: str = "",
    trace: agents.Trace = agents.NULL_TRACE,
) -> Optional[dict]:
    """Returns {"title": str, "data_uri": str} for the one diagram chosen
    to illustrate `text`, or None if no diagram was chosen, the subject
    allows none, the teacher turned illustrations off, or anything about
    producing one failed."""
    if not settings_store.get_text_settings()["include_illustration"]:
        return None

    role = agents.resolve(ROLE, main_model)
    if not role.enabled:
        return None

    subject = subject or resolve_subject(None, "")
    allowed = visual_prompts.allowed_templates(
        subject.visual_templates, settings_store.free_drawing_enabled()
    )
    if not allowed:
        return None

    illustration_trace = trace.child("illustrator", "Subagent de ilustrație")
    tool = visual_prompts.tool_schema(
        "trimite_ilustratie",
        "Decide dacă textul are nevoie de o ilustrație și, dacă da, alege șablonul și completează-l.",
        allowed,
    )
    try:
        spec = await agents.call_json(
            ROLE,
            _SYSTEM,
            _prompt(text, allowed, unit="textul"),
            main_model=main_model,
            tool=tool,
            trace=illustration_trace,
            step="visual",
        )
    except AgentError:
        logger.info("text illustrator subagent failed", exc_info=True)
        return None

    template = str(spec.get("template") or "none")
    if template == "none" or template not in allowed:
        illustration_trace.event("visual", "skip", detail="textul e clar fără ilustrație")
        return None

    colors = theme_mod.theme_colors_dict(subject.label, text[:200])
    free_description = ""
    if template == "free":
        free_description = str(spec.get("description") or "").strip() or text[:1200]

    illustration_trace.event("draw", "start", detail=template)
    png_bytes = await visual_prompts.render(
        spec, colors, free_description=free_description, trace=illustration_trace, main_model=main_model
    )
    illustration_trace.event("draw", "ok" if png_bytes else "fail", detail=template)
    if not png_bytes:
        return None

    return {
        "title": visual_prompts.spec_title(spec),
        "data_uri": python_sandbox.png_data_uri(png_bytes),
        "template": template,
    }
