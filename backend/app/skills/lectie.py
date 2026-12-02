"""Skill: short explanatory lesson text."""

from ..services import text_illustrator
from ..services.prompts import grade_label
from .base import EditResult, FinalizeResult, Skill
from .registry import register


def _prompt(grade: int, subject: str, topic: str) -> str:
    return (
        f"Scrie o explicație scurtă (150-250 de cuvinte) pentru subiectul "
        f'"{topic}" din materia "{subject}", potrivită pentru {grade_label(grade)}. '
        "Împarte textul în paragrafe scurte. La final, adaugă o secțiune "
        '"Să ținem minte:" cu 2-3 puncte esențiale, și o întrebare de reflecție '
        "pentru elev."
    )


async def _finalize(raw_text: str) -> FinalizeResult:
    ui_result = {"kind": "text", "text": raw_text}
    illustration = await text_illustrator.generate_illustration(raw_text)
    if illustration:
        ui_result["illustration"] = illustration
    return FinalizeResult(ui_result=ui_result, save_bytes=raw_text.encode("utf-8"))


def _apply_edit(payload: dict) -> EditResult:
    return EditResult(save_bytes=(payload.get("text") or "").encode("utf-8"))


register(
    Skill(
        id="lectie",
        label="Lecție",
        emoji="📘",
        description="Explicație scurtă, pe înțelesul copiilor, cu puncte esențiale la final.",
        kind="text",
        extension="md",
        temperature=0.6,
        max_tokens=6144,
        prompt_builder=_prompt,
        finalize=_finalize,
        apply_edit=_apply_edit,
    )
)
