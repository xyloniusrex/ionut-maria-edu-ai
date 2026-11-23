import asyncio
import json
from pathlib import Path
from typing import AsyncGenerator, Literal, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from ..nvidia_client import get_async_client
from ..services import prompts, python_sandbox, quiz_player, settings_store, storage
from ..services.catalog import DEFAULT_MODEL_ID
from ..services.json_extract import extract_json
from ..services.pptx_builder import build_presentation
from ..services.python_sandbox import SandboxError

router = APIRouter()

ContentType = Literal["lectie", "poveste", "quiz", "prezentare", "animatie"]

# (prompt builder, sampling temperature, max_tokens) per content type.
# max_tokens is generous because several NVIDIA-hosted models (e.g. the
# default Nemotron 3.5 Lightning) are reasoning models that spend a chunk of
# the budget on a hidden chain-of-thought (streamed separately as
# `reasoning_content`, never counted as real output) before writing the
# actual answer — too small a budget means the model gets cut off mid-thought
# with zero visible content.
_BUILDERS = {
    "lectie": (prompts.lesson_prompt, 0.6, 4096),
    "poveste": (prompts.story_prompt, 0.6, 4096),
    "quiz": (prompts.quiz_prompt, 0.4, 4096),
    "prezentare": (prompts.presentation_prompt, 0.5, 6144),
    "animatie": (prompts.animation_prompt, 0.4, 8192),
}


class GenerateRequest(BaseModel):
    model: str = Field(default=DEFAULT_MODEL_ID)
    grade: int = Field(ge=0, le=4)
    subject: str
    topic: str
    content_type: ContentType


class SaveEditRequest(BaseModel):
    path: str
    content_type: ContentType
    text: Optional[str] = None
    quiz: Optional[dict] = None
    outline: Optional[dict] = None
    source: Optional[str] = None


def _system_prompt(grade: int) -> str:
    base = prompts.base_system_prompt(grade)
    return prompts.with_custom_style(base, settings_store.get_custom_system_prompt())


def _ndjson(obj: dict) -> bytes:
    return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")


async def _stream_chat(model: str, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int):
    """Yields (kind, text) pairs: kind is "content" for the real answer, or
    "reasoning" for a reasoning model's hidden chain-of-thought (surfaced to
    the UI as live "thinking" activity, never saved or counted as output)."""
    client = get_async_client()
    stream = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
        stream=True,
    )
    try:
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                yield "content", delta.content
            reasoning = (delta.model_extra or {}).get("reasoning_content")
            if reasoning:
                yield "reasoning", reasoning
    finally:
        close = getattr(stream, "close", None)
        if close:
            await close()


async def _with_idle_timeout(agen: AsyncGenerator, idle_timeout: float) -> AsyncGenerator:
    """Re-yields everything from `agen`, aborting with TimeoutError if no
    item arrives within `idle_timeout` seconds — a reasoning model can
    legitimately run long as long as it keeps producing tokens, so this
    times out stalls, not slow-but-active generations."""
    try:
        while True:
            try:
                item = await asyncio.wait_for(agen.__anext__(), timeout=idle_timeout)
            except StopAsyncIteration:
                return
            yield item
    finally:
        await agen.aclose()


async def _finalize(content_type: str, raw_text: str) -> tuple[dict, bytes]:
    """Turn the fully-streamed raw model text into (result for the UI, bytes to save to disk)."""
    if content_type in ("lectie", "poveste"):
        return {"kind": "text", "text": raw_text}, raw_text.encode("utf-8")

    if content_type == "quiz":
        try:
            quiz = extract_json(raw_text)
        except ValueError as exc:
            raise ValueError(f"Nu am putut interpreta quiz-ul generat: {exc}") from exc
        return {"kind": "quiz", "quiz": quiz}, json.dumps(quiz, ensure_ascii=False, indent=2).encode("utf-8")

    if content_type == "prezentare":
        try:
            outline = extract_json(raw_text)
        except ValueError as exc:
            raise ValueError(f"Nu am putut interpreta structura prezentării: {exc}") from exc
        pptx_bytes = build_presentation(outline)
        return {"kind": "presentation", "outline": outline}, pptx_bytes

    try:
        # Runs a blocking subprocess for up to ~35s — must not block the
        # event loop (that would also stall cancellation/disconnect
        # detection for every other in-flight request).
        gif_bytes = await asyncio.to_thread(python_sandbox.run_animation_code, raw_text)
    except SandboxError as exc:
        raise ValueError(str(exc)) from exc
    source = python_sandbox.strip_code_fences(raw_text)
    return {"kind": "animation", "source": source, "gif_data_uri": python_sandbox.gif_data_uri(gif_bytes)}, gif_bytes


@router.post("/api/generate/stream")
async def generate_stream(req: GenerateRequest):
    async def events():
        try:
            yield _ndjson({"phase": "connecting"})
            system_prompt = _system_prompt(req.grade)
            builder, temperature, max_tokens = _BUILDERS[req.content_type]
            user_prompt = builder(req.grade, req.subject, req.topic)
            idle_timeout = settings_store.get_model_timeout_seconds()

            raw_text = ""
            yield _ndjson({"phase": "generating"})
            chat = _stream_chat(req.model, system_prompt, user_prompt, temperature, max_tokens)
            async for kind, text in _with_idle_timeout(chat, idle_timeout):
                if kind == "reasoning":
                    yield _ndjson({"phase": "thinking", "text": text})
                else:
                    raw_text += text
                    yield _ndjson({"phase": "delta", "text": text})

            if not raw_text.strip():
                yield _ndjson(
                    {
                        "phase": "error",
                        "detail": (
                            "Modelul a răspuns gol — probabil a epuizat limita de tokeni "
                            "cât încă „gândea” (vizibil mai sus), fără să ajungă la răspunsul "
                            "propriu-zis. Încearcă din nou sau alege un alt model."
                        ),
                    }
                )
                return

            yield _ndjson({"phase": "processing"})
            try:
                result, save_bytes = await _finalize(req.content_type, raw_text)
            except ValueError as exc:
                yield _ndjson({"phase": "error", "detail": str(exc)})
                return

            saved, display = None, None
            try:
                saved = storage.save_file(
                    settings_store.get_save_subfolder(), req.topic, req.content_type, save_bytes
                )
                display = storage.display_path(saved)
            except (ValueError, OSError) as exc:
                yield _ndjson({"phase": "save_error", "detail": str(exc)})

            yield _ndjson(
                {
                    "phase": "done",
                    "result": result,
                    "saved_path": str(saved) if saved else None,
                    "display_path": display,
                }
            )
        except asyncio.CancelledError:
            raise
        except asyncio.TimeoutError:
            yield _ndjson(
                {
                    "phase": "error",
                    "detail": (
                        f"Modelul nu a mai răspuns de {settings_store.get_model_timeout_seconds()}s "
                        "(timeout) — a fost întrerupt. Încearcă din nou, alege un alt model, sau "
                        "crește timeout-ul din Setări."
                    ),
                }
            )
        except RuntimeError as exc:
            yield _ndjson({"phase": "error", "detail": str(exc)})
        except Exception as exc:  # noqa: BLE001 — surfaced to the UI as-is
            yield _ndjson({"phase": "error", "detail": f"Eroare la apelul NVIDIA API: {exc}"})

    return StreamingResponse(events(), media_type="application/x-ndjson")


@router.post("/api/save-edit")
def save_edit(req: SaveEditRequest):
    try:
        path = storage.ensure_within_root(Path(req.path))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    response: dict = {}
    if req.content_type in ("lectie", "poveste"):
        path.write_text(req.text or "", encoding="utf-8")
    elif req.content_type == "quiz":
        path.write_text(json.dumps(req.quiz or {}, ensure_ascii=False, indent=2), encoding="utf-8")
    elif req.content_type == "prezentare":
        path.write_bytes(build_presentation(req.outline or {}))
    elif req.content_type == "animatie":
        try:
            gif_bytes = python_sandbox.run_animation_code(req.source or "")
        except SandboxError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        path.write_bytes(gif_bytes)
        response["gif_data_uri"] = python_sandbox.gif_data_uri(gif_bytes)
        response["source"] = python_sandbox.strip_code_fences(req.source or "")

    storage.relax_perms(path)
    response["saved_path"] = str(path)
    response["display_path"] = storage.display_path(path)
    return response


@router.get("/api/download")
def download_file(path: str):
    try:
        resolved = storage.ensure_within_root(Path(path))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not resolved.is_file():
        raise HTTPException(status_code=404, detail="Fișierul nu a fost găsit.")
    return FileResponse(resolved, filename=resolved.name)


@router.get("/api/quiz-player", response_class=HTMLResponse)
def quiz_player_page(path: str):
    try:
        resolved = storage.ensure_within_root(Path(path))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not resolved.is_file():
        raise HTTPException(status_code=404, detail="Fișierul nu a fost găsit.")
    try:
        quiz = json.loads(resolved.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise HTTPException(status_code=400, detail=f"Fișierul quiz nu este JSON valid: {exc}") from exc
    return HTMLResponse(quiz_player.render_quiz_player_html(quiz))
