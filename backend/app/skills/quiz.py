"""Skill: multiple-choice quiz, returned as structured JSON (via a forced
tool call on tool-capable models — see `tool_schema` below — or free-text
+ JSON-extraction otherwise)."""

import json

from ..errors import E_JSON_PARSE, HarnessError
from ..services.json_extract import extract_json
from ..services.prompts import grade_label
from .base import EditResult, FinalizeResult, Skill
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


def _prompt(grade: int, subject: str, topic: str) -> str:
    return (
        f'Creează un quiz cu 5 întrebări cu răspunsuri multiple despre "{topic}" '
        f'(materia "{subject}") pentru {grade_label(grade)}. '
        "Răspunde STRICT cu JSON valid, fără text explicativ înainte sau după, "
        "exact în acest format:\n"
        "{\n"
        '  "title": "Titlul quizului",\n'
        '  "questions": [\n'
        "    {\n"
        '      "question": "Textul întrebării",\n'
        '      "options": ["opțiune A", "opțiune B", "opțiune C"],\n'
        '      "correct_index": 0,\n'
        '      "explanation": "De ce este corect răspunsul, pe scurt"\n'
        "    }\n"
        "  ]\n"
        "}"
    )


async def _finalize(raw_text: str) -> FinalizeResult:
    try:
        quiz = extract_json(raw_text)
    except ValueError as exc:
        raise HarnessError(E_JSON_PARSE, detail=str(exc)) from exc
    return FinalizeResult(
        ui_result={"kind": "quiz", "quiz": quiz},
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
        description="5 întrebări cu răspunsuri multiple și explicații.",
        kind="quiz",
        extension="json",
        temperature=0.4,
        max_tokens=4096,
        prompt_builder=_prompt,
        finalize=_finalize,
        apply_edit=_apply_edit,
        tool_schema=TOOL_SCHEMA,
    )
)
