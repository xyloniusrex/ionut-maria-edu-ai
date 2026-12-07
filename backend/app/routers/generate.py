import asyncio
import json
from pathlib import Path
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from .. import plugins, skills
from ..errors import (
    E_EMPTY_RESPONSE,
    E_IDLE_TIMEOUT,
    E_POST_PROCESS_TIMEOUT,
    E_SAVE_FAILED,
    E_UNKNOWN,
    E_UPSTREAM_ERROR,
    HarnessError,
)
from ..nvidia_client import get_async_client
from ..services import agents, memories, prompts, quiz_player, settings_store, storage
from ..services import style_options, subjects
from ..services.catalog import supports_tools
from ..skills.base import GenerationContext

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


def _default_model_if_blank(v: str) -> str:
    """An empty model id means the sidebar's picker never populated — the
    `/api/models` call failed or was still in flight when the teacher
    pressed "Generează". Falling back to the teacher's saved default model
    (or the catalog default) here turns what used to be a confusing
    upstream 4xx ("model '' not found") into a generation that simply
    works."""
    return v.strip() or settings_store.fallback_model()


class GenerateRequest(BaseModel):
    model: str = Field(default="")
    grade: int = Field(ge=0, le=4)
    subject: str
    # The subject profile's id, when the sidebar knows it (see
    # services/subjects.py). Optional, and matched from `subject`'s text
    # when absent, so an older client — or a teacher who typed a subject
    # that isn't in the list — keeps working.
    subject_id: Optional[str] = None
    topic: str
    content_type: str
    # The three per-generation writing options (see services/style_options.py).
    # Left out or unknown, each falls back to the subject's override, then
    # to the teacher's saved default — never a 422.
    tone: Optional[str] = None
    length: Optional[str] = None
    detail: Optional[str] = None

    _validate_content_type = field_validator("content_type")(_validate_content_type)
    _default_model = field_validator("model")(_default_model_if_blank)

    def style_options(self, subject: subjects.ResolvedSubject) -> dict:
        return style_options.resolve(
            {"tone": self.tone, "length": self.length, "detail": self.detail}, subject.style
        )


class SaveEditRequest(BaseModel):
    path: str
    content_type: str
    text: Optional[str] = None
    quiz: Optional[dict] = None
    outline: Optional[dict] = None
    source: Optional[str] = None

    _validate_content_type = field_validator("content_type")(_validate_content_type)


def _system_prompt(grade: int, subject: subjects.ResolvedSubject, options: dict, skill_id: str) -> str:
    """The one place the full prompt chain is assembled — see the comment
    at the foot of `services/prompts.py` for the order and why it is that
    order. Every subagent of every pipeline is handed the result verbatim
    (via `GenerationContext.system_prompt`), so there is exactly one
    prompt in the system that can state a rule, and no call that can miss
    one."""
    base = prompts.base_system_prompt(
        grade, allows_foreign_language=subject.profile.allows_foreign_language
    )
    styled = prompts.with_subject_profile(base, subject.prompt_block())
    styled = prompts.with_style_options(styled, style_options.instructions(options))
    styled = prompts.with_custom_style(styled, settings_store.get_custom_system_prompt())
    return prompts.with_memories(styled, memories.prompt_block(subject.id, grade, skill_id))


def _has_content(raw: str) -> bool:
    """Whether a streamed answer contains anything at all to work with.

    `raw.strip()` was the old test, and it is not enough: measured against
    the live endpoint, a forced tool call came back with the arguments
    string `"{}"` — a syntactically fine, completely empty answer. That is
    the same failure as an empty response (the model spent its budget
    thinking) wearing a different hat, so it deserves the same retry
    rather than a confusing parse error downstream."""
    return any(ch.isalnum() for ch in raw)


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
    # None, not the module default: a stream's total duration is
    # legitimately unbounded as long as tokens keep arriving, and
    # `_with_idle_timeout` below is the right deadline for it.
    client = get_async_client(timeout=None)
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


# How often the UI is told the post-processing step is still alive. The
# agent events in between arrive as they happen; this is the heartbeat for
# the stretches where a single subagent is simply taking its time.
PROGRESS_TICK_SECONDS = 2.0

# How often the finalize task is polled, which is also how quickly an
# agent event reaches the browser. Cheap: it is one `wait_for` on an
# already-shielded task, not a busy loop.
POLL_SECONDS = 0.25

# How many times a generation that came back completely empty is tried
# before giving up with E_EMPTY_RESPONSE. Two, not more: a model that
# fails twice in a row is failing for a reason a third attempt won't
# fix, and every attempt costs the teacher another full wait.
EMPTY_RESPONSE_ATTEMPTS = 2


async def _finalize_with_progress(skill, raw_text: str, ctx: GenerationContext, queue: asyncio.Queue, budget: float):
    """Runs `skill.finalize` while forwarding everything the agents report
    plus a `processing` heartbeat, then yields the FinalizeResult itself.

    Finalizing is where the whole multi-agent fan-out happens — a slide
    agent per slide, its subagents, every sandboxed render. That is
    legitimately tens of seconds, and before agents reported anything it
    emitted a bare "still working" tick, which is indistinguishable from
    a hang. Now the heartbeat says how long, and the agent events say
    what is actually happening; `budget` (Settings -> Agenți) makes the
    wait finite."""
    loop = asyncio.get_running_loop()
    started = loop.time()
    task = asyncio.ensure_future(skill.finalize(raw_text, ctx))
    last_tick = -PROGRESS_TICK_SECONDS

    def drain():
        events = []
        while not queue.empty():
            events.append(_ndjson(queue.get_nowait()))
        return events

    try:
        while True:
            for event in drain():
                yield event
            elapsed = loop.time() - started
            if elapsed - last_tick >= PROGRESS_TICK_SECONDS:
                yield _ndjson({"phase": "processing", "elapsed_seconds": round(elapsed, 1)})
                last_tick = elapsed
            if elapsed > budget:
                raise asyncio.TimeoutError
            try:
                result = await asyncio.wait_for(asyncio.shield(task), timeout=POLL_SECONDS)
            except asyncio.TimeoutError:
                continue
            for event in drain():
                yield event
            yield result
            return
    finally:
        if not task.done():
            task.cancel()


@router.get("/api/style-options")
def read_style_options():
    """The tone/length/detail pickers the sidebar renders, plus the saved
    defaults to preselect — served from the same module that turns a
    selection into prompt text, so the options can't drift from what the
    model is actually told."""
    return style_options.manifest()


@router.get("/api/subjects")
def read_subjects():
    """The subject profiles the sidebar picker renders (and the per-subject
    fine-tuning panel edits), with the teacher's overrides already
    included — see services/subjects.py."""
    return subjects.manifest()


@router.post("/api/generate/stream")
async def generate_stream(req: GenerateRequest):
    async def events():
        try:
            yield _ndjson({"phase": "connecting"})
            skill = skills.get(req.content_type)
            subject = subjects.resolve(req.subject_id, req.subject)
            options = req.style_options(subject)
            system_prompt = _system_prompt(req.grade, subject, options, skill.id)
            pipeline = agents.pipeline_enabled(skill.id)

            # A subject may pin its own model (Settings -> Materii), which
            # is what every "the model chosen at generation time" agent
            # role then inherits.
            main_model = subject.model or req.model
            main = agents.main_call_config(skill.id, main_model, skill.temperature, skill.max_tokens)

            # Agent progress has to cross from inside `finalize` (deep in
            # a pipeline, many coroutines down) out to this NDJSON stream.
            # A queue, not a callback that writes to the response: the
            # response can only be written from this generator.
            queue: asyncio.Queue = asyncio.Queue()
            ctx = GenerationContext(
                skill_id=skill.id,
                grade=req.grade,
                topic=req.topic,
                subject=subject,
                deck=subjects.effective_deck(subject),
                model=main["model"],
                requested_model=req.model,
                system_prompt=system_prompt,
                pipeline=pipeline,
                trace=agents.Trace(emit=queue.put_nowait),
            )

            user_prompt = skill.prompt_builder(ctx)
            idle_timeout = settings_store.get_model_timeout_seconds()
            # With the pipeline on, the streamed call produces a *plan*,
            # so it carries the plan's tool schema, not the finished
            # material's (see skills/base.Skill.plan_tool_schema).
            wanted_tool = skill.plan_tool_schema if pipeline else skill.tool_schema

            yield _ndjson(
                {
                    "phase": "pipeline",
                    "enabled": pipeline,
                    "skill": skill.id,
                    "subject": {"id": subject.id, "label": subject.label},
                    "model": main["model"],
                    "stage": "plan" if pipeline else "content",
                }
            )

            # A reasoning model can spend its whole token budget on hidden
            # "thinking" and never reach an answer — measured directly
            # against the catalog default on the `prezentare` prompt,
            # which produced 17.5k characters of reasoning and zero
            # content on one run and answered normally on the next. That
            # is the literal meaning of "sometimes it doesn't load", and
            # a plain retry is the honest fix for it: nothing about the
            # request was wrong, the model just didn't finish.
            # The plan call was the only call in the harness without the
            # subagents' model fallback (see services/agents.call), and it
            # is the one that matters most: nothing downstream runs without
            # it. Measured — the catalog default returned the tool-call
            # arguments `"{}"` for the quiz plan on both attempts, so the
            # whole generation failed on a model that answers other
            # prompts fine. The last attempt now switches to the model
            # measured reliable for bounded calls, exactly as a subagent's
            # does.
            attempt_models = [main["model"]] * EMPTY_RESPONSE_ATTEMPTS
            if (
                settings_store.get_agent_settings()["fallback_model"]
                and main["model"] != agents.STRUCTURED
            ):
                attempt_models[-1] = agents.STRUCTURED

            raw_text = ""
            for attempt, attempt_model in enumerate(attempt_models):
                if attempt > 0:
                    yield _ndjson(
                        {
                            "phase": "retrying",
                            "attempt": attempt + 1,
                            "of": len(attempt_models),
                            "model": attempt_model,
                            "fallback": attempt_model != main["model"],
                        }
                    )
                raw_text = ""
                yield _ndjson({"phase": "generating"})
                tool = wanted_tool if (wanted_tool and supports_tools(attempt_model)) else None
                chat = _stream_chat(
                    attempt_model,
                    system_prompt,
                    user_prompt,
                    main["temperature"],
                    main["max_tokens"],
                    tool=tool,
                )
                async for kind, text in _with_idle_timeout(chat, idle_timeout):
                    if kind == "reasoning":
                        yield _ndjson({"phase": "thinking", "text": text})
                    else:
                        raw_text += text
                        yield _ndjson({"phase": "delta", "text": text})
                if _has_content(raw_text):
                    break

            if not _has_content(raw_text):
                yield _ndjson({"phase": "error", **HarnessError(E_EMPTY_RESPONSE).to_dict()})
                return

            # The generator yields NDJSON bytes to pass straight through
            # (the progress ticks and every agent event) and, exactly once
            # at the end, the FinalizeResult itself.
            budget = float(settings_store.get_agent_settings()["post_process_timeout_seconds"])
            try:
                finalized = None
                async for event in _finalize_with_progress(skill, raw_text, ctx, queue, budget):
                    if isinstance(event, bytes):
                        yield event
                    else:
                        finalized = event
                if finalized is None:
                    raise HarnessError(E_UNKNOWN, detail="finalize produced no result")
            except asyncio.TimeoutError:
                yield _ndjson({"phase": "error", **HarnessError(E_POST_PROCESS_TIMEOUT).to_dict()})
                return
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
