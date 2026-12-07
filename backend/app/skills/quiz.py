"""Skill: multiple-choice quiz.

With the multi-agent pipeline on, the streamed call plans what each
question tests, one agent writes each question, and a reviewer checks
every marked answer (see `services/quiz_pipeline.py`) — the one check
worth paying for here, since a quiz that marks a correct answer wrong
teaches the opposite of the lesson.

With the pipeline off, one call returns the whole quiz as structured JSON
(via a forced tool call on tool-capable models — see `tool_schema` — or
free-text + JSON-extraction otherwise), exactly as before.
"""

import json

from ..errors import E_JSON_PARSE, E_MARKDOWN_PARSE, HarnessError
from ..services import quiz_pipeline, settings_store
from ..services.json_extract import extract_json
from ..services.prompts import grade_label
from .base import EditResult, FinalizeResult, GenerationContext, Skill
from .registry import register

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "trimite_quiz",
        "description": "Trimite quiz-ul generat, cu titlu și întrebări.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "questions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "question": {"type": "string"},
                            "options": {"type": "array", "items": {"type": "string"}},
                            "correct_index": {"type": "integer"},
                            "explanation": {"type": "string"},
                        },
                        "required": ["question", "options", "correct_index"],
                    },
                },
            },
            "required": ["title", "questions"],
        },
    },
}

# The plan is Markdown, not JSON (one format for all three pipelines — see
# `services/deck_pipeline.py`), so the plan call carries it as a string.
PLAN_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "trimite_plan_quiz",
        "description": "Trimite planul quizului (ce verifică fiecare întrebare și cât de grea este).",
        "parameters": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
}


def _single_call_prompt(ctx: GenerationContext) -> str:
    quiz = settings_store.get_quiz_settings()
    explanation_field = (
        '      "explanation": "De ce este corect răspunsul, pe scurt"\n'
        if quiz["include_explanations"]
        else ""
    )
    options = ", ".join(f'"opțiune {chr(65 + i)}"' for i in range(int(quiz["options"])))
    return (
        f'Creează un quiz cu {int(quiz["questions"])} întrebări cu răspunsuri multiple despre '
        f'"{ctx.topic}" (materia "{ctx.subject.label}") pentru {grade_label(ctx.grade)}. '
        f'Fiecare întrebare are exact {int(quiz["options"])} variante, dintre care una singură corectă. '
        f"{quiz_pipeline.DIFFICULTY_PLAN.get(quiz['difficulty'], '')}\n"
        "Răspunde STRICT cu JSON valid, fără text explicativ înainte sau după, "
        "exact în acest format:\n"
        "{\n"
        '  "title": "Titlul quizului",\n'
        '  "questions": [\n'
        "    {\n"
        '      "question": "Textul întrebării",\n'
        f'      "options": [{options}],\n'
        '      "correct_index": 0' + (",\n" if explanation_field else "\n")
        + explanation_field
        + "    }\n"
        "  ]\n"
        "}"
    )


def _prompt(ctx: GenerationContext) -> str:
    if ctx.pipeline:
        return quiz_pipeline.plan_prompt(ctx.grade, ctx.subject, ctx.topic)
    return _single_call_prompt(ctx)


async def _finalize(raw_text: str, ctx: GenerationContext) -> FinalizeResult:
    if ctx.pipeline:
        try:
            result = await quiz_pipeline.build_quiz(
                raw_text,
                grade=ctx.grade,
                subject=ctx.subject,
                topic=ctx.topic,
                system_prompt=ctx.system_prompt,
                main_model=ctx.model,
                trace=ctx.trace,
            )
            quiz, report = result.quiz, result.report
        except ValueError as exc:
            # Only reached when no question agent produced a valid
            # question at all (an unreadable plan no longer fails —
            # quiz_pipeline writes without one). The plan is Markdown, so
            # this is a Markdown failure, not the JSON one the
            # single-call path reports.
            raise HarnessError(E_MARKDOWN_PARSE, detail=str(exc)) from exc
    else:
        try:
            quiz = extract_json(raw_text)
        except ValueError as exc:
            raise HarnessError(E_JSON_PARSE, detail=str(exc)) from exc
        report = {"pipeline": "single", "steps": []}

    return FinalizeResult(
        ui_result={"kind": "quiz", "quiz": quiz, "agents": report},
        save_bytes=json.dumps(quiz, ensure_ascii=False, indent=2).encode("utf-8"),
    )


def _apply_edit(payload: dict) -> EditResult:
    quiz = payload.get("quiz") or {}
    return EditResult(save_bytes=json.dumps(quiz, ensure_ascii=False, indent=2).encode("utf-8"))


register(
    Skill(
        id="quiz",
        label="Quiz",
        emoji="❓",
        description=(
            "Întrebări cu răspunsuri multiple și explicații, cu răspunsurile verificate de un "
            "subagent separat (număr de întrebări: Setări → Quiz-uri)."
        ),
        kind="quiz",
        extension="json",
        temperature=0.4,
        max_tokens=4096,
        prompt_builder=_prompt,
        finalize=_finalize,
        apply_edit=_apply_edit,
        tool_schema=TOOL_SCHEMA,
        plan_tool_schema=PLAN_TOOL_SCHEMA,
    )
)
