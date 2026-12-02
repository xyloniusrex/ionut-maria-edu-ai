import asyncio
import json
from pathlib import Path
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from .. import plugins, skills
from ..errors import E_EMPTY_RESPONSE, E_IDLE_TIMEOUT, E_SAVE_FAILED, E_UPSTREAM_ERROR, E_UNKNOWN, HarnessError
from ..nvidia_client import get_async_client
from ..services import prompts, quiz_player, settings_store, storage
from ..services.catalog import DEFAULT_MODEL_ID, supports_tools

router = APIRouter()


def _harness_error(exc: Exception) -> HarnessError:
    """Normalizes any caught exception into a HarnessError, so every error
    event the UI sees has the same {code, what, why, how} shape — falls
    back to the generic E_UNKNOWN code for anything not already mapped at
    its raise site."""
    if isinstance(exc, HarnessError):
        return exc
    return HarnessError(E_UNKNOWN, detail=str(exc))


def _validate_content_type(v: str) -> str:
    skills.get(v)  # raises ValueError -> FastAPI turns this into a 422
    return v


class GenerateRequest(BaseModel):
    model: str = Field(default=DEFAULT_MODEL_ID)
    grade: int = Field(ge=0, le=4)
    subject: str
    topic: str
    content_type: str

    _validate_content_type = field_validator("content_type")(_validate_content_type)


class SaveEditRequest(BaseModel):
    path: str
    content_type: str
    text: Optional[str] = None
    quiz: Optional[dict] = None
    outline: Optional[dict] = None
    source: Optional[str] = None

    _validate_content_type = field_validator("content_type")(_validate_content_type)


def _system_prompt(grade: int) -> str:
    base = prompts.base_system_prompt(grade)
    return prompts.with_custom_style(base, settings_store.get_custom_system_prompt())


def _ndjson(obj: dict) -> bytes:
    return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")


async def _stream_chat(
    model: str, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int, tool: Optional[dict] = None
):
    """Yields (kind, text) pairs: kind is "content" for the real answer, or
    "reasoning" for a reasoning model's hidden chain-of-thought (surfaced to
    the UI as live "thinking" activity, never saved or counted as output).

    When `tool` is given (an OpenAI-format {"type":"function",...} spec),
    forces a call to that one function via `tool_choice` and streams its
    arguments as "content" — empirically verified against the live NVIDIA
    endpoint that a forced single-tool call streams its JSON arguments
    cleanly with zero stray `delta.content`, so no separate accumulation
    channel is needed; `reasoning_content` still streams separately exactly
    as in the free-text path, since the model still "thinks" before calling
    the tool."""
    client = get_async_client()
    kwargs = {}
    if tool is not None:
        kwargs["tools"] = [tool]
        kwargs["tool_choice"] = {"type": "function", "function": {"name": tool["function"]["name"]}}
    stream = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
        stream=True,
        **kwargs,
    )
    try:
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                yield "content", delta.content
            for tool_call in delta.tool_calls or []:
                if tool_call.function and tool_call.function.arguments:
                    yield "content", tool_call.function.arguments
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


@router.post("/api/generate/stream")
async def generate_stream(req: GenerateRequest):
    async def events():
        try:
            yield _ndjson({"phase": "connecting"})
            skill = skills.get(req.content_type)
            system_prompt = _system_prompt(req.grade)
            user_prompt = skill.prompt_builder(req.grade, req.subject, req.topic)
            idle_timeout = settings_store.get_model_timeout_seconds()
            tool = skill.tool_schema if (skill.tool_schema and supports_tools(req.model)) else None

            raw_text = ""
            yield _ndjson({"phase": "generating"})
            chat = _stream_chat(req.model, system_prompt, user_prompt, skill.temperature, skill.max_tokens, tool=tool)
            async for kind, text in _with_idle_timeout(chat, idle_timeout):
                if kind == "reasoning":
                    yield _ndjson({"phase": "thinking", "text": text})
                else:
                    raw_text += text
                    yield _ndjson({"phase": "delta", "text": text})

            if not raw_text.strip():
                yield _ndjson({"phase": "error", **HarnessError(E_EMPTY_RESPONSE).to_dict()})
                return

            yield _ndjson({"phase": "processing"})
            try:
                finalized = await skill.finalize(raw_text)
            except ValueError as exc:
                yield _ndjson({"phase": "error", **_harness_error(exc).to_dict()})
                return

            saved, display = None, None
            try:
                saved = storage.save_file(
                    settings_store.get_save_subfolder(), req.topic, skill.id, skill.extension, finalized.save_bytes
                )
                display = storage.display_path(saved)
            except (ValueError, OSError) as exc:
                yield _ndjson({"phase": "save_error", **HarnessError(E_SAVE_FAILED, detail=str(exc)).to_dict()})

            if saved:
                artifact = plugins.SavedArtifact(
                    path=saved, skill_id=skill.id, kind=skill.kind, topic=req.topic, display_path=display
                )
                for plugin in plugins.all():
                    if skill.kind not in plugin.accepts or not plugin.is_configured():
                        continue
                    try:
                        result = await plugin.after_save(artifact)
                    except Exception as exc:  # noqa: BLE001 — a plugin failing never aborts the response
                        err = _harness_error(exc)
                        result = plugins.PluginResult(label=plugin.label, ok=False, detail=err.what, code=err.code)
                    if result:
                        yield _ndjson(
                            {
                                "phase": "plugin_result",
                                "plugin_id": plugin.id,
                                "label": result.label,
                                "ok": result.ok,
                                "url": result.url,
                                "detail": result.detail,
                                "code": result.code,
                            }
                        )

            yield _ndjson(
                {
                    "phase": "done",
                    "result": finalized.ui_result,
                    "saved_path": str(saved) if saved else None,
                    "display_path": display,
                }
            )
        except asyncio.CancelledError:
            raise
        except asyncio.TimeoutError:
            timeout_s = settings_store.get_model_timeout_seconds()
            yield _ndjson({"phase": "error", **HarnessError(E_IDLE_TIMEOUT, detail=f"timeout={timeout_s}s").to_dict()})
        except HarnessError as exc:
            yield _ndjson({"phase": "error", **exc.to_dict()})
        except Exception as exc:  # noqa: BLE001 — surfaced to the UI as a structured E_UPSTREAM_ERROR
            yield _ndjson({"phase": "error", **HarnessError(E_UPSTREAM_ERROR, detail=str(exc)).to_dict()})

    return StreamingResponse(events(), media_type="application/x-ndjson")


@router.post("/api/save-edit")
def save_edit(req: SaveEditRequest):
    try:
        path = storage.ensure_within_root(Path(req.path))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    skill = skills.get(req.content_type)
    try:
        edit = skill.apply_edit(req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=_harness_error(exc).to_dict()) from exc

    path.write_bytes(edit.save_bytes)
    storage.relax_perms(path)

    response = dict(edit.extra)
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
