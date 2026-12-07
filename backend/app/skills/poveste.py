"""Skill: short educational story.

Same two paths as `lectie` (see `services/text_pipeline.py`), with one
difference that matters: a story is assembled without section headings.
The planner still plans scenes — beginning, complication, attempt,
discovery, ending — because that is what keeps a generated story from
being three paragraphs that restate each other; the reader just never
sees the seams.
"""

from ..services import settings_store, signature, text_illustrator, text_pipeline
from ..services.prompts import grade_label
from .base import EditResult, FinalizeResult, GenerationContext, Skill
from .registry import register


# The plan is Markdown (one format for all three pipelines — see
# services/deck_pipeline.py), carried as a single string argument. Forcing
# this call is what keeps a reasoning model from spending its whole token
# budget on hidden "thinking" and returning nothing at all (measured; see
# services/catalog.py).
PLAN_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "trimite_plan",
        "description": "Trimite planul materialului (secțiunile și ce acoperă fiecare).",
        "parameters": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
}

def _single_call_prompt(ctx: GenerationContext) -> str:
    text = settings_store.get_text_settings()
    return (
        f"Scrie o poveste scurtă și prietenoasă ({int(text['words_min'])}-{int(text['words_max'])} "
        f"de cuvinte) care învață un copil din {grade_label(ctx.grade)} despre "
        f'"{ctx.topic}" (materia "{ctx.subject.label}"). '
        "Folosește personaje simpatice (copii, animale sau obiecte vorbitoare). "
        "Povestea trebuie să aibă un început, o întâmplare și o concluzie clară "
        "care explică ideea educativă. Nu folosi violență sau momente triste."
    )


def _prompt(ctx: GenerationContext) -> str:
    if ctx.pipeline:
        return text_pipeline.plan_prompt(text_pipeline.STORY, ctx.grade, ctx.subject, ctx.topic)
    return _single_call_prompt(ctx)


async def _finalize(raw_text: str, ctx: GenerationContext) -> FinalizeResult:
    report = {"pipeline": "single", "steps": []}
    text = raw_text
    if ctx.pipeline:
        try:
            result = await text_pipeline.build_text(
                raw_text,
                shape=text_pipeline.STORY,
                grade=ctx.grade,
                subject=ctx.subject,
                topic=ctx.topic,
                system_prompt=ctx.system_prompt,
                main_model=ctx.model,
                trace=ctx.trace,
            )
            text, report = result.text, result.report
        except ValueError:
            ctx.trace.child("planner", "Arhitect de text").event(
                "plan", "fail", detail="planul nu a putut fi citit; se folosește textul generat"
            )

    # Signed before anything else sees it, so what the editor shows is
    # exactly what the .md file holds — and so a teacher who doesn't want
    # the credit line on this one can simply delete it, which `apply_edit`
    # then honours instead of stamping it back on.
    text = signature.with_markdown_signature(text)

    ui_result = {"kind": "text", "text": text, "agents": report}
    illustration = await text_illustrator.generate_illustration(
        text, subject=ctx.subject, main_model=ctx.model, trace=ctx.trace
    )
    if illustration:
        ui_result["illustration"] = illustration
    return FinalizeResult(ui_result=ui_result, save_bytes=text.encode("utf-8"))


def _apply_edit(payload: dict) -> EditResult:
    return EditResult(save_bytes=(payload.get("text") or "").encode("utf-8"))


register(
    Skill(
        id="poveste",
        label="Poveste",
        emoji="📖",
        description="Poveste educativă scurtă, cu personaje simpatice și o concluzie clară.",
        kind="text",
        extension="md",
        temperature=0.6,
        max_tokens=6144,
        prompt_builder=_prompt,
        finalize=_finalize,
        apply_edit=_apply_edit,
        plan_tool_schema=PLAN_TOOL_SCHEMA,
    )
)
