"""Skill: short educational animation.

The one skill with no multi-agent pipeline, on purpose: its single call
already produces nothing but a plan. The model only fills a small
structured JSON spec (one of three templates);
the actual matplotlib script is generated deterministically by
`services.animation_templates`, then executed in the sandbox. This keeps
animation quality independent of the chosen model's coding ability — the
house pattern worth reusing for any future skill that risks depending on a
model writing correct code.
"""

import asyncio

from ..errors import E_ANIMATION_SPEC, E_SANDBOX_FAILED, E_SANDBOX_REJECTED, E_SANDBOX_TIMEOUT, HarnessError
from ..services import animation_templates, python_sandbox
from ..services.animation_templates import AnimationSpecError
from ..services.json_extract import extract_json
from ..services.prompts import grade_label
from ..services.python_sandbox import SandboxError
from .base import EditResult, FinalizeResult, GenerationContext, Skill
from .registry import register

_SANDBOX_CODE_BY_KEYWORD = (
    ("durat prea mult", E_SANDBOX_TIMEOUT),
    ("interzis", E_SANDBOX_REJECTED),
    ("eroare de sintaxă", E_SANDBOX_REJECTED),
)


def _sandbox_error(exc: SandboxError) -> HarnessError:
    """SandboxError carries one Romanian message for several distinct
    failure shapes (see services/python_sandbox.py) — map it to the
    specific error code by the phrasing it already uses, falling back to
    the generic "failed" code for anything else (missing output, non-zero
    exit, empty GIF)."""
    message = str(exc)
    for keyword, spec in _SANDBOX_CODE_BY_KEYWORD:
        if keyword in message:
            return HarnessError(spec, detail=message)
    return HarnessError(E_SANDBOX_FAILED, detail=message)


def _prompt(ctx: GenerationContext) -> str:
    return (
        f'Creează o schemă (JSON) pentru o animație educațională scurtă despre "{ctx.topic}" '
        f'(materia "{ctx.subject.label}"), potrivită pentru {grade_label(ctx.grade)}. '
        "Nu scrii cod — alegi UNUL dintre aceste trei șabloane, pe cel mai potrivit "
        "pentru subiect, și completezi câmpurile lui:\n"
        '- "sequence": pentru procese/etape (ex: ciclul apei, anotimpurile, '
        "metamorfoza unui fluture, pașii unei povești) — între 2 și 6 pași, "
        "fiecare cu un emoji și un text scurt.\n"
        '- "counting": pentru numărat/adunare/scădere simplă — un emoji repetat '
        "de un număr de ori (maximum 12).\n"
        '- "bar_growth": pentru comparații simple de mărimi/cantități — între 2 '
        "și 6 bare, fiecare cu o etichetă scurtă și o valoare numerică.\n"
        "Răspunde STRICT cu JSON valid, fără text explicativ înainte sau după, "
        "într-unul din aceste formate (include DOAR câmpurile șablonului ales):\n"
        "{\n"
        '  "template": "sequence",\n'
        '  "title": "Titlul animației",\n'
        '  "caption": "O propoziție scurtă (opțional)",\n'
        '  "steps": [{"emoji": "☀️", "label": "text scurt"}]\n'
        "}\n"
        "sau\n"
        "{\n"
        '  "template": "counting",\n'
        '  "title": "Titlul animației",\n'
        '  "caption": "O propoziție scurtă (opțional)",\n'
        '  "items": {"emoji": "🍎", "count": 5}\n'
        "}\n"
        "sau\n"
        "{\n"
        '  "template": "bar_growth",\n'
        '  "title": "Titlul animației",\n'
        '  "caption": "O propoziție scurtă (opțional)",\n'
        '  "bars": [{"label": "text scurt", "value": 3}]\n'
        "}\n"
        "Textul (title, caption, label) trebuie să fie în limba română, scurt și "
        "potrivit vârstei."
    )


async def _finalize(raw_text: str, ctx: GenerationContext) -> FinalizeResult:
    try:
        spec = animation_templates.normalize_spec(extract_json(raw_text))
    except (ValueError, AnimationSpecError) as exc:
        raise HarnessError(E_ANIMATION_SPEC, detail=str(exc)) from exc

    source = animation_templates.build_source(spec)
    try:
        # Blocking subprocess for up to ~35s — must not block the event
        # loop (that would also stall cancellation/disconnect detection for
        # every other in-flight request).
        gif_bytes = await asyncio.to_thread(python_sandbox.run_animation_code, source)
    except SandboxError as exc:
        raise _sandbox_error(exc) from exc
    return FinalizeResult(
        ui_result={
            "kind": "animation",
            "source": source,
            "gif_data_uri": python_sandbox.gif_data_uri(gif_bytes),
            # No fan-out to report: this skill's single call *is* its plan
            # (see the module docstring — the model fills a template spec
            # and the drawing code is generated deterministically), so
            # there is nothing for per-unit agents to do here.
            "agents": {"pipeline": "single", "steps": []},
        },
        save_bytes=gif_bytes,
    )


def _apply_edit(payload: dict) -> EditResult:
    source = payload.get("source") or ""
    try:
        gif_bytes = python_sandbox.run_animation_code(source)
    except SandboxError as exc:
        raise _sandbox_error(exc) from exc
    return EditResult(
        save_bytes=gif_bytes,
        extra={
            "gif_data_uri": python_sandbox.gif_data_uri(gif_bytes),
            "source": python_sandbox.strip_code_fences(source),
        },
    )


register(
    Skill(
        id="animatie",
        label="Animație",
        emoji="🎬",
        description="Animație scurtă (GIF), dintr-un șablon desenat deterministic, rulată într-un sandbox izolat.",
        kind="animation",
        extension="gif",
        temperature=0.4,
        max_tokens=4096,
        prompt_builder=_prompt,
        finalize=_finalize,
        apply_edit=_apply_edit,
    )
)
