"""Skill: short educational story."""

from ..services import text_illustrator
from ..services.prompts import grade_label
from .base import EditResult, FinalizeResult, Skill
from .registry import register


def _prompt(grade: int, subject: str, topic: str) -> str:
    return (
        f'Scrie o poveste scurtă și prietenoasă (200-350 de cuvinte) care învață '
        f'un copil din {grade_label(grade)} despre "{topic}" (materia "{subject}"). '
        "Folosește personaje simpatice (copii, animale sau obiecte vorbitoare). "
        "Povestea trebuie să aibă un început, o întâmplare și o concluzie clară "
        "care explică ideea educativă. Nu folosi violență sau momente triste."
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
    )
)
