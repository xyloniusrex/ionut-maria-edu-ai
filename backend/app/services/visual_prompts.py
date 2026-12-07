"""One place for "which pictures can a model ask for, and how is one
drawn" — the instruction text per diagram template, the tool schema that
offers them, and the render step behind them.

The same six template descriptions used to be written out twice, almost
but not quite identically, in `diagram_subagent.py` (per deck) and
`text_illustrator.py` (per lesson). Those paragraphs are the hard-won part
of this feature — every clause in them ("NU amesteca unități diferite",
"2-4 CUVINTE fiecare, NU propoziții complete", "EXACT aceleași cifre
scrise în text") exists because a model did the wrong thing without it —
and keeping two copies in sync by hand was never going to hold once a
third caller appeared. The per-slide visual subagent
(`slide_agents.py`) is that third caller.

Two things are new here, both only possible once the text is shared:

  - a template allowlist. A subject profile says which shapes make sense
    for it (`subjects.SubjectProfile.visual_templates`), so a music slide
    is never offered the map of Romania and a maths slide is never
    offered a bar chart of incomparable units. The tool schema's enum and
    the prompt are both built from that one list, so the model is not
    told about an option it would then be refused.
  - one `render` entry point, so "normalize the spec, build the script,
    run it in the sandbox, or hand it to the free drawer" exists once
    instead of three times.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Dict, Iterable, Optional, Sequence, Tuple

from . import diagram_templates, free_drawing, geo_data, python_sandbox
from .diagram_templates import DiagramSpecError
from .python_sandbox import SandboxError

logger = logging.getLogger(__name__)

# Every template's spec fields, as JSON-schema properties — the union of
# these is what a tool schema offering several templates has to declare.
_FIELDS: Dict[str, dict] = {
    "bar_chart": {
        "bars": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"label": {"type": "string"}, "value": {"type": "number"}},
            },
        }
    },
    "process": {"steps": {"type": "array", "items": {"type": "string"}}},
    "parts": {"parts": {"type": "array", "items": {"type": "string"}}},
    "equation": {
        "op": {"type": "string", "enum": ["+", "-"]},
        "a": {"type": "integer"},
        "b": {"type": "integer"},
        "result": {"type": "integer"},
    },
    "map": {"points": {"type": "array", "items": {"type": "string"}}},
    "free": {"description": {"type": "string"}},
}


def _map_rule() -> str:
    return (
        '- "map": DOAR dacă slide-ul menționează explicit 1-5 locuri din LISTA DE MAI JOS (un oraș, un munte, '
        'un râu sau o regiune din România) — completează "points": ["Nume exact din listă", ...], EXACT cum '
        "este scris în listă (nu traduce, nu prescurta, nu inventa diacritice diferite). NU alege un loc care "
        "nu e în listă — dacă e menționat alt loc (din afara României, sau unul care nu e în listă), pur și "
        'simplu nu-l include. Dacă niciun loc din listă nu e menționat, nu alege "map".\n'
        f"  Orașe: {', '.join(geo_data.CITY_NAMES)}\n"
        f"  Munți: {', '.join(geo_data.MOUNTAIN_NAMES)}\n"
        f"  Râuri: {', '.join(geo_data.RIVER_NAMES)}\n"
        f"  Regiuni istorice: {', '.join(geo_data.REGION_NAMES)}\n"
        f"  Altele: {', '.join(geo_data.OTHER_NAMES)}"
    )


# The instruction for each template. Written for the per-slide caller
# ("slide-ul"); `rules_block` rewrites that one word for callers whose
# unit is a whole text instead of a slide, which is the only difference
# the two original copies actually had.
_RULES: Dict[str, str] = {
    "bar_chart": (
        '- "bar_chart": DOAR dacă slide-ul compară 2-6 valori care măsoară EXACT ACELAȘI LUCRU, '
        'în aceeași unitate (ex: toate sunt „distanța de la Soare în km”, sau toate sunt „numărul de luni”) — '
        "NU amesteca unități diferite (ex: nu pune într-un singur grafic o valoare în kilometri și alta în grade "
        "sau în ani) și NU inventa o valoare dacă slide-ul nu o menționează explicit pentru acel element. "
        'Dacă nu găsești cel puțin 2 valori cu adevărat comparabile, alege "none" '
        '(completează "bars": [{"label": "...", "value": N}]).'
    ),
    "process": (
        '- "process": DOAR dacă slide-ul descrie 2-5 etape sau pași, în ordine '
        '(completează "steps": ["etichetă scurtă", ...] — 2-4 CUVINTE fiecare, NU propoziții complete; '
        "ex: „Evaporarea apei”, nu „Apa se transformă în vapori sub căldura Soarelui”)."
    ),
    "parts": (
        '- "parts": DOAR dacă slide-ul enumeră 2-4 componente ale unui întreg, fără ordine '
        '(completează "parts": ["etichetă scurtă", ...] — 1-3 CUVINTE fiecare, ca o etichetă, nu o propoziție).'
    ),
    "equation": (
        '- "equation": DOAR dacă slide-ul conține EXACT un calcul de adunare sau scădere scris clar '
        '(ex: „7 + 5 = 12”) — completează "op" ("+" sau "-"), "a", "b" și "result" cu EXACT aceleași cifre '
        "scrise în text, fără să le modifici sau să le inventezi. Dacă slide-ul nu conține niciun calcul "
        'explicit cu cifre, nu alege "equation".'
    ),
    "map": _map_rule,  # type: ignore[dict-item]  — callable, resolved in rules_block
    "free": (
        '- "free": DOAR dacă slide-ul cere imaginea LUCRULUI ÎN SINE, pe care niciun șablon de mai sus '
        "nu o poate reda (ex: părțile unei plante, un triunghi cu laturile marcate, Soarele și planetele, "
        "un ceas care arată o oră, un termometru, forma unui organ, un circuit simplu) — completează "
        '"description" cu o descriere clară, în română, a ce trebuie să apară în desen și cum sunt '
        "etichetate elementele (2-4 propoziții). Nu alege „free” pentru ceva ce un șablon de mai sus "
        "redă deja bine, și nu-l alege doar ca să existe un desen."
    ),
}

_NONE_RULE = (
    '- "none": diagrama nu ar adăuga nimic real — alege asta pentru majoritatea slide-urilor, '
    "nu forța o diagramă doar ca să existe una."
)


def allowed_templates(candidates: Iterable[str], free_enabled: bool) -> Tuple[str, ...]:
    """The templates actually offered: the subject's list, minus "free"
    when the teacher has free drawing turned off, de-duplicated and in the
    subject's own preference order."""
    result = []
    for name in candidates:
        if name not in _RULES or name in result:
            continue
        if name == "free" and not free_enabled:
            continue
        result.append(name)
    return tuple(result)


def rules_block(allowed: Sequence[str], unit: str = "slide-ul") -> str:
    """The "choose one of these templates" section of a prompt, for the
    offered templates only. `unit` names what is being illustrated, so the
    same rules read correctly for a slide, a lesson or a story."""
    lines = [_NONE_RULE]
    for name in allowed:
        rule = _RULES[name]
        lines.append(rule() if callable(rule) else rule)
    block = "\n".join(lines)
    return block if unit == "slide-ul" else block.replace("slide-ul", unit)


def tool_schema(name: str, description: str, allowed: Sequence[str], *, per_slide: bool = False) -> dict:
    """An OpenAI-format tool definition for one visual choice (or one per
    slide, when `per_slide`), whose template enum lists only `allowed`
    plus "none"."""
    properties: dict = {
        "template": {"type": "string", "enum": ["none", *allowed]},
        "title": {"type": "string"},
    }
    for template in allowed:
        properties.update(_FIELDS[template])

    if per_slide:
        properties = {"slide_index": {"type": "integer"}, **properties}
        inner = {"type": "object", "properties": properties, "required": ["slide_index", "template"]}
        params = {
            "type": "object",
            "properties": {"diagrams": {"type": "array", "items": inner}},
            "required": ["diagrams"],
        }
    else:
        params = {"type": "object", "properties": properties, "required": ["template"]}

    return {"type": "function", "function": {"name": name, "description": description, "parameters": params}}


async def render(
    spec: dict,
    colors: dict,
    *,
    free_description: str = "",
    trace=None,
    main_model: str = "",
) -> Optional[bytes]:
    """The PNG bytes for one chosen visual, or None if it couldn't be
    produced. Never raises: every caller treats a missing picture as a
    degraded unit, never as a failure, so the error handling belongs here
    rather than in each of them.

    "free" is routed to `free_drawing.draw` (model-written matplotlib, run
    in the same sandbox); every other template is normalized, turned into
    a deterministic script, and run in the sandbox."""
    template = (spec or {}).get("template")
    if not template or template == "none":
        return None

    if template == "free":
        description = free_description or str(spec.get("description") or "").strip()
        if not description:
            return None
        kwargs = {"main_model": main_model}
        if trace is not None:
            kwargs["trace"] = trace
        return await free_drawing.draw(description, colors, **kwargs)

    try:
        normalized = diagram_templates.normalize_spec(spec)
        source = diagram_templates.build_source(normalized, colors)
        return await asyncio.to_thread(python_sandbox.run_image_code, source)
    except (DiagramSpecError, SandboxError):
        logger.info("diagram render skipped (%s)", template, exc_info=True)
        return None
    except Exception:  # noqa: BLE001 — a picture is never worth failing a generation for
        logger.warning("diagram render failed unexpectedly", exc_info=True)
        return None


def spec_title(spec: dict) -> str:
    return str((spec or {}).get("title") or "").strip()
