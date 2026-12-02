"""A second, narrow model call that decides whether a single illustrative
diagram would help a `lectie`/`poveste` skill's generated text, and if so
returns a small structured spec for it — the same house pattern as
`diagram_subagent.py` (the per-slide version of this for `prezentare`):
the model only ever picks a template and fills short text/numbers, the
actual drawing code is deterministic and runs in the same sandbox.

Fully best-effort: this function never raises. A failure anywhere — the
subagent call, the spec, the sandboxed render — just means the text gets
no illustration; lectie/poveste generation has already succeeded by the
time this runs.
"""

import asyncio
import logging
from typing import Optional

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
        "name": "trimite_ilustratie",
        "description": "Decide dacă textul are nevoie de o ilustrație/diagramă, și dacă da, alege șablonul și completează-l.",
        "parameters": {
            "type": "object",
            "properties": {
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
            "required": ["template"],
        },
    },
}

_SYSTEM = "Răspunzi STRICT conform schemei cerute (apelând funcția dată), fără text în plus."


def _prompt(text: str) -> str:
    return (
        "Citește textul de mai jos (o lecție sau o poveste pentru elevi din clasele primare) și "
        "decide dacă O SINGURĂ diagramă ilustrativă l-ar ajuta pe un elev să înțeleagă mai bine "
        "conținutul, sau dacă textul e deja suficient de clar fără una.\n\n"
        "Alege UNUL dintre șabloane:\n"
        '- "none": diagrama nu ar adăuga nimic real — alege asta dacă nu ești sigur.\n'
        '- "bar_chart": DOAR dacă textul compară 2-6 valori care măsoară EXACT ACELAȘI LUCRU, în '
        'aceeași unitate — NU inventa o valoare dacă textul nu o menționează explicit '
        '(completează "bars": [{"label": "...", "value": N}]).\n'
        '- "process": DOAR dacă textul descrie 2-5 etape sau pași, în ordine '
        '(completează "steps": ["etichetă scurtă", ...] — 2-4 CUVINTE fiecare, NU propoziții complete).\n'
        '- "parts": DOAR dacă textul enumeră 2-4 componente ale unui întreg, fără ordine '
        '(completează "parts": ["etichetă scurtă", ...] — 1-3 CUVINTE fiecare).\n'
        '- "equation": DOAR dacă textul conține EXACT un calcul de adunare sau scădere scris clar '
        '(ex: „7 + 5 = 12”) — completează "op" ("+" sau "-"), "a", "b" și "result" cu EXACT aceleași '
        "cifre scrise în text, fără să le modifici sau să le inventezi.\n"
        '- "map": DOAR dacă textul menționează explicit 1-5 locuri din LISTA DE MAI JOS (un oraș, un '
        'munte, un râu sau o regiune din România) — completează "points": ["Nume exact din listă", ...], '
        "EXACT cum este scris în listă.\n"
        f"  Orașe: {', '.join(geo_data.CITY_NAMES)}\n"
        f"  Munți: {', '.join(geo_data.MOUNTAIN_NAMES)}\n"
        f"  Râuri: {', '.join(geo_data.RIVER_NAMES)}\n"
        f"  Regiuni istorice: {', '.join(geo_data.REGION_NAMES)}\n"
        f"  Altele: {', '.join(geo_data.OTHER_NAMES)}\n\n"
        'Completează și "title" (titlul diagramei, scurt) când alegi un șablon diferit de "none".\n\n'
        "Textul:\n"
        f"{text}"
    )


async def _call_subagent(text: str) -> Optional[dict]:
    # Same model choice as diagram_subagent, and for the same reason: this
    # is a bounded, forced-tool-call JSON task, unrelated to whichever
    # model the teacher picked for the actual lectie/poveste generation.
    model = "nvidia/nemotron-3-ultra-550b-a55b"
    client = get_async_client()
    kwargs = {}
    if supports_tools(model):
        kwargs["tools"] = [TOOL_SCHEMA]
        kwargs["tool_choice"] = {"type": "function", "function": {"name": "trimite_ilustratie"}}
    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": _prompt(text)},
        ],
        temperature=0.2,
        max_tokens=1024,
        **kwargs,
    )
    message = response.choices[0].message
    raw = message.tool_calls[0].function.arguments if message.tool_calls else (message.content or "")
    return extract_json(raw)


async def generate_illustration(text: str) -> Optional[dict]:
    """Returns {"title": str, "data_uri": str} for the one diagram chosen
    to illustrate `text`, or None if no diagram was chosen or anything
    about producing one failed."""
    try:
        spec = await _call_subagent(text)
    except Exception:  # noqa: BLE001 — best-effort subagent, never fatal
        logger.warning("text illustrator subagent call failed", exc_info=True)
        return None

    if not isinstance(spec, dict) or spec.get("template") in (None, "none"):
        return None

    colors = theme_mod.theme_colors_dict(text[:200])
    try:
        normalized = diagram_templates.normalize_spec(spec)
        source = diagram_templates.build_source(normalized, colors)
        png_bytes = await asyncio.to_thread(python_sandbox.run_image_code, source)
    except (DiagramSpecError, SandboxError):
        logger.warning("text illustration render failed", exc_info=True)
        return None

    return {"title": normalized.get("title") or "", "data_uri": python_sandbox.png_data_uri(png_bytes)}
