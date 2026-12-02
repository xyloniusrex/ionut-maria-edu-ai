"""A second, narrow model call that decides — slide by slide, from the
outline `prezentare` already produced — whether a diagram would actually
help, and if so returns a small structured spec for it (see
`diagram_templates.py`). Mirrors the `animatie` skill's house pattern: the
model only ever picks a template and fills short text/numbers; the actual
drawing code is deterministic and runs in the same sandbox as animations.

Fully best-effort: this function never raises. A failure anywhere — the
subagent call, one slide's spec, one slide's sandboxed render — just means
that slide gets no diagram. Presentation generation has already succeeded
by the time this runs, and a missing illustration is a far smaller problem
than a broken one.
"""

import asyncio
import logging
from typing import List, Optional

from ..nvidia_client import get_async_client
from . import diagram_templates
from . import geo_data
from . import pptx_theme as theme_mod
from . import python_sandbox
from .catalog import supports_tools
from .diagram_templates import DiagramSpecError
from .json_extract import extract_json
from .python_sandbox import SandboxError

logger = logging.getLogger(__name__)

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "trimite_diagrame",
        "description": "Pentru fiecare slide din listă, alege dacă i se potrivește o diagramă.",
        "parameters": {
            "type": "object",
            "properties": {
                "diagrams": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "slide_index": {"type": "integer"},
                            "template": {
                                "type": "string",
                                "enum": ["none", "bar_chart", "process", "parts", "equation", "map"],
                            },
                            "title": {"type": "string"},
                            "bars": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {"label": {"type": "string"}, "value": {"type": "number"}},
                                },
                            },
                            "steps": {"type": "array", "items": {"type": "string"}},
                            "parts": {"type": "array", "items": {"type": "string"}},
                            "op": {"type": "string", "enum": ["+", "-"]},
                            "a": {"type": "integer"},
                            "b": {"type": "integer"},
                            "result": {"type": "integer"},
                            "points": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["slide_index", "template"],
                    },
                }
            },
            "required": ["diagrams"],
        },
    },
}

_SYSTEM = "Răspunzi STRICT conform schemei cerute (apelând funcția dată), fără text în plus."


def _prompt(outline: dict) -> str:
    lines = [
        "Pentru fiecare slide de mai jos, decide dacă o diagramă l-ar ajuta pe un elev să "
        "înțeleagă mai bine conținutul, sau dacă textul e deja suficient de clar fără una.",
        "",
        "Pentru FIECARE slide, alege UNUL dintre șabloane:",
        '- "none": diagrama nu ar adăuga nimic real — alege asta pentru majoritatea slide-urilor, '
        "nu forța o diagramă doar ca să existe una.",
        '- "bar_chart": DOAR dacă slide-ul compară 2-6 valori care măsoară EXACT ACELAȘI LUCRU, '
        'în aceeași unitate (ex: toate sunt „distanța de la Soare în km”, sau toate sunt „numărul de luni”) — '
        "NU amesteca unități diferite (ex: nu pune într-un singur grafic o valoare în kilometri și alta în grade "
        "sau în ani) și NU inventa o valoare dacă slide-ul nu o menționează explicit pentru acel element. "
        'Dacă nu găsești cel puțin 2 valori cu adevărat comparabile, alege "none" '
        '(completează "bars": [{"label": "...", "value": N}]).',
        '- "process": DOAR dacă slide-ul descrie 2-5 etape sau pași, în ordine '
        '(completează "steps": ["etichetă scurtă", ...] — 2-4 CUVINTE fiecare, NU propoziții complete; '
        'ex: „Evaporarea apei”, nu „Apa se transformă în vapori sub căldura Soarelui”).',
        '- "parts": DOAR dacă slide-ul enumeră 2-4 componente ale unui întreg, fără ordine '
        '(completează "parts": ["etichetă scurtă", ...] — 1-3 CUVINTE fiecare, ca o etichetă, nu o propoziție).',
        '- "equation": DOAR dacă slide-ul conține EXACT un calcul de adunare sau scădere scris clar '
        '(ex: „7 + 5 = 12”) — completează "op" ("+" sau "-"), "a", "b" și "result" cu EXACT aceleași cifre '
        "scrise în text, fără să le modifici sau să le inventezi. Dacă slide-ul nu conține niciun calcul "
        'explicit cu cifre, nu alege "equation".',
        '- "map": DOAR dacă slide-ul menționează explicit 1-5 locuri din LISTA DE MAI JOS (un oraș, un munte, '
        'un râu sau o regiune din România) — completează "points": ["Nume exact din listă", ...], EXACT cum '
        "este scris în listă (nu traduce, nu prescurta, nu inventa diacritice diferite). NU alege un loc care "
        'nu e în listă — dacă slide-ul menționează alt loc (din afara României, sau unul care nu e în listă), '
        'pur și simplu nu-l include. Dacă niciun loc din listă nu e menționat, nu alege "map".\n'
        f"  Orașe: {', '.join(geo_data.CITY_NAMES)}\n"
        f"  Munți: {', '.join(geo_data.MOUNTAIN_NAMES)}\n"
        f"  Râuri: {', '.join(geo_data.RIVER_NAMES)}\n"
        f"  Regiuni istorice: {', '.join(geo_data.REGION_NAMES)}\n"
        f"  Altele: {', '.join(geo_data.OTHER_NAMES)}",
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


async def _call_subagent(outline: dict) -> list:
    # Deliberately not catalog.DEFAULT_MODEL_ID: that model (Nemotron 3.5
    # Lightning) is a reasoning model empirically prone to spending its
    # whole token budget on hidden "thinking" even under a forced tool
    # call (see prezentare's own max_tokens history) — it did exactly that
    # here too, at 2048 tokens, and returned nothing at all. Nemotron 3
    # Ultra proved fast and reliable for bounded JSON-shaped tasks in the
    # same testing, so this subagent call uses it regardless of which
    # model the teacher picked for the main content.
    model = "nvidia/nemotron-3-ultra-550b-a55b"
    client = get_async_client()
    kwargs = {}
    if supports_tools(model):
        kwargs["tools"] = [TOOL_SCHEMA]
        kwargs["tool_choice"] = {"type": "function", "function": {"name": "trimite_diagrame"}}
    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": _prompt(outline)},
        ],
        temperature=0.2,
        max_tokens=4096,
        **kwargs,
    )
    message = response.choices[0].message
    raw = message.tool_calls[0].function.arguments if message.tool_calls else (message.content or "")
    data = extract_json(raw)
    diagrams = data.get("diagrams")
    if not isinstance(diagrams, list):
        raise ValueError("Răspunsul subagentului de diagrame nu conține o listă.")
    return diagrams


def _theme_colors(outline: dict) -> dict:
    slides = outline.get("slides", [])
    headings = " ".join(item.get("heading", "") for item in slides)
    return theme_mod.theme_colors_dict(outline.get("title", ""), outline.get("subtitle", ""), headings)


async def generate_diagrams(outline: dict) -> List[Optional[bytes]]:
    """Returns a list the same length as `outline["slides"]`: each entry is
    either the slide's diagram PNG bytes, or None (no diagram chosen for
    that slide, or something about it failed)."""
    slides = outline.get("slides", [])
    results: List[Optional[bytes]] = [None] * len(slides)
    if not slides:
        return results

    try:
        raw_diagrams = await _call_subagent(outline)
    except Exception:  # noqa: BLE001 — best-effort subagent, never fatal
        logger.warning("diagram subagent call failed", exc_info=True)
        return results

    colors = _theme_colors(outline)

    for entry in raw_diagrams:
        if not isinstance(entry, dict) or entry.get("template") == "none":
            continue
        try:
            idx = int(entry.get("slide_index", -1))
        except (TypeError, ValueError):
            continue
        if not (0 <= idx < len(slides)) or results[idx] is not None:
            continue
        try:
            spec = diagram_templates.normalize_spec(entry)
            source = diagram_templates.build_source(spec, colors)
            png_bytes = await asyncio.to_thread(python_sandbox.run_image_code, source)
        except (DiagramSpecError, SandboxError):
            logger.warning("diagram for slide %d skipped", idx, exc_info=True)
            continue
        results[idx] = png_bytes

    return results
