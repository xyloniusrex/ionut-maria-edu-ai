from io import BytesIO
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..nvidia_client import get_client
from ..services import prompts, settings_store
from ..services.animation_builder import sanitize_animation_html
from ..services.catalog import DEFAULT_MODEL_ID
from ..services.json_extract import extract_json
from ..services.pptx_builder import build_presentation

router = APIRouter()

ContentType = Literal["lectie", "poveste", "quiz", "prezentare", "animatie"]


class GenerateRequest(BaseModel):
    model: str = Field(default=DEFAULT_MODEL_ID)
    grade: int = Field(ge=0, le=4)
    subject: str
    topic: str
    content_type: ContentType


def _chat(model: str, system_prompt: str, user_prompt: str, temperature: float = 0.6) -> str:
    try:
        client = get_client()
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            max_tokens=2048,
        )
    except Exception as exc:  # noqa: BLE001 — surfaced to the UI as-is
        raise HTTPException(status_code=502, detail=f"Eroare la apelul NVIDIA API: {exc}") from exc

    content = response.choices[0].message.content
    if not content:
        raise HTTPException(status_code=502, detail="Modelul a răspuns gol.")
    return content


def _system_prompt(grade: int) -> str:
    base = prompts.base_system_prompt(grade)
    return prompts.with_custom_style(base, settings_store.get_custom_system_prompt())


@router.post("/api/generate/text")
def generate_text(req: GenerateRequest):
    if req.content_type not in ("lectie", "poveste"):
        raise HTTPException(status_code=400, detail="Folosește content_type 'lectie' sau 'poveste'.")

    builder = prompts.lesson_prompt if req.content_type == "lectie" else prompts.story_prompt
    system_prompt = _system_prompt(req.grade)
    user_prompt = builder(req.grade, req.subject, req.topic)
    text = _chat(req.model, system_prompt, user_prompt)
    return {"content_type": req.content_type, "text": text}


@router.post("/api/generate/quiz")
def generate_quiz(req: GenerateRequest):
    system_prompt = _system_prompt(req.grade)
    user_prompt = prompts.quiz_prompt(req.grade, req.subject, req.topic)
    raw = _chat(req.model, system_prompt, user_prompt, temperature=0.4)
    try:
        quiz = extract_json(raw)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=f"Nu am putut interpreta quiz-ul generat: {exc}") from exc
    return {"content_type": "quiz", "quiz": quiz}


@router.post("/api/generate/presentation")
def generate_presentation(req: GenerateRequest):
    system_prompt = _system_prompt(req.grade)
    user_prompt = prompts.presentation_prompt(req.grade, req.subject, req.topic)
    raw = _chat(req.model, system_prompt, user_prompt, temperature=0.5)
    try:
        outline = extract_json(raw)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=f"Nu am putut interpreta structura prezentării: {exc}") from exc

    pptx_bytes = build_presentation(outline)
    filename = f"{req.topic.strip().replace(' ', '_') or 'prezentare'}.pptx"
    return StreamingResponse(
        BytesIO(pptx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/api/generate/animation")
def generate_animation(req: GenerateRequest):
    system_prompt = _system_prompt(req.grade)
    user_prompt = prompts.animation_prompt(req.grade, req.subject, req.topic)
    raw = _chat(req.model, system_prompt, user_prompt, temperature=0.7)
    html = sanitize_animation_html(raw)
    return {"content_type": "animatie", "html": html}
