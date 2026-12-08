import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Callable, List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from .. import plugins, skills
from ..errors import (
    E_EMPTY_RESPONSE,
    E_INTERNAL,
    E_REFINE_OFF,
    E_REFINE_PARSE,
    E_REFINE_UNSUPPORTED,
    E_SAVE_FAILED,
    E_UNKNOWN,
    E_UPSTREAM_ERROR,
    HarnessError,
)
from ..nvidia_client import get_async_client
from ..services import agents, memories, prompts, quiz_player, refine, settings_store, storage
from ..services import style_options, subjects
from ..services.catalog import supports_tools
from ..skills.base import GenerationContext

router = APIRouter()
logger = logging.getLogger(__name__)


def _harness_error(exc: Exception) -> HarnessError:
    """Normalizes any caught exception into a HarnessError, so every error
    event the UI sees has the same {code, what, why, how} shape — falls
    back to the generic E_UNKNOWN code for anything not already mapped at
    its raise site."""
    if isinstance(exc, HarnessError):
        return exc
    return HarnessError(E_UNKNOWN, detail=f"{type(exc).__name__}: {exc}")


# Everything the provider SDK and its transport raise comes from these two
# packages. Used only to tell "NVIDIA failed" apart from "we failed",
# matched by module name rather than by importing the exception classes so
# a new SDK error type needs no change here.
_UPSTREAM_MODULES = ("openai", "httpx", "httpcore")


def _unexpected_error(exc: Exception) -> HarnessError:
    """The catch-all's verdict: was this actually upstream's fault?

    It used to answer "yes" unconditionally, and that was not a cosmetic
    inaccuracy. A plain `NameError` in this app's own code — a module used
    in a function whose file never imported it — was reported to the
    teacher as „Apelul către API-ul NVIDIA a eșuat”, with no traceback
    anywhere, which is about the most expensive way a bug can present
    itself: it sends everyone to check their API key and their network
    while the real fault sits in a file that was edited ten minutes ago.

    So: errors from the provider SDK or its transport stay
    E_UPSTREAM_ERROR; anything else is ours, says so, and is logged with
    its full traceback."""
    if isinstance(exc, HarnessError):
        return exc
    origin = type(exc).__module__.split(".")[0]
    if origin in _UPSTREAM_MODULES:
        return HarnessError(E_UPSTREAM_ERROR, detail=f"{type(exc).__name__}: {exc}")
    logger.exception("internal error during generation")
    return HarnessError(E_INTERNAL, detail=f"{type(exc).__name__}: {exc}")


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
    # An exact number of slides for this one generation, overriding the
    # house style's range (Setări → Prezentări). None means "use the
    # range", which is what every non-presentation skill always sends.
    slide_count: Optional[int] = Field(default=None, ge=1, le=30)

    _validate_content_type = field_validator("content_type")(_validate_content_type)
    _default_model = field_validator("model")(_default_model_if_blank)

    def style_options(self, subject: subjects.ResolvedSubject) -> dict:
        return style_options.resolve(
            {"tone": self.tone, "length": self.length, "detail": self.detail}, subject.style
        )

    def deck(self, subject: subjects.ResolvedSubject) -> dict:
        """The house style this generation renders with: the subject's
        effective deck, with an exact slide count pinned over its range
        when the sidebar asked for one.

        Pinned by collapsing the range rather than by adding a third
        field, because `slides_min`/`slides_max` is what every reader
        downstream already consults — the architect's prompt, the plan
        parser's cap, the editor's "N slide-uri (stil: X–Y)" line. One
        exact count is simply the range where both ends agree, and
        `coerce_deck` re-validates it like any other stored value."""
        deck = subjects.effective_deck(subject)
        if self.slide_count:
            deck = settings_store.coerce_deck(
                {**deck, "slides_min": self.slide_count, "slides_max": self.slide_count}
            )
        return deck


class RefineRequest(BaseModel):
    """One follow-up on material that already exists.

    `artifact` is the editor's current state in the same envelope
    `/api/save-edit` takes — `{"outline": ...}`, `{"quiz": ...}`,
    `{"text": ...}`, `{"source": ...}` — so the editor hands the identical
    object to both endpoints and a revised artifact is saved by exactly
    the code path a hand-edited one is.

    No tone/length/detail: a follow-up is an instruction about *this*
    material, and the writing style it was generated with is already in
    the material itself. The saved defaults still reach the model through
    the system prompt."""

    model: str = Field(default="")
    grade: int = Field(ge=0, le=4)
    subject: str
    subject_id: Optional[str] = None
    topic: str = ""
    content_type: str
    instruction: str
    artifact: dict = Field(default_factory=dict)
    # Earlier instructions from this editing session, oldest first — see
    # services/refine.HISTORY_LIMIT for why only the instructions travel
    # and not the artifacts they produced.
    history: List[str] = Field(default_factory=list)

    _validate_content_type = field_validator("content_type")(_validate_content_type)
    _default_model = field_validator("model")(_default_model_if_blank)

    @field_validator("instruction")
    @classmethod
    def _instruction_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Scrie ce vrei să modific.")
        return v.strip()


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


def _error_event(error: HarnessError, *, phase: str = "error", **context) -> bytes:
    """One failure, on its way to the browser *and* into the server log.

    Both, because an error that only travels inside the NDJSON stream
    leaves `docker compose up` showing a plain `200 OK` for a generation
    that visibly failed — which is exactly how a timeout becomes
    impossible to tell apart from an upstream error after the fact. The
    code and the detail are what distinguish them, so they go to the log
    where they can be read later."""
    logger.warning(
        "%s: %s%s%s",
        error.code,
        error.what,
        f" | detail={error.detail}" if error.detail else "",
        "".join(f" | {key}={value}" for key, value in context.items()),
    )
    return _ndjson({"phase": phase, **error.to_dict()})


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
    # No deadline: a stream runs for as long as the model keeps working.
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


# Nothing here enforces a deadline, on purpose.
#
# There used to be three: an idle timeout on the stream, a separate
# allowance for the first token, and a budget for the whole
# post-processing stage. Every one of them was capable of killing a
# generation that was working, and none of them could tell "slow" apart
# from "stuck" — because from out here those look identical, and the
# difference only matters to the person waiting.
#
# A generation now ends exactly three ways: the model finishes, the model
# errors, or the teacher presses ⏹. That last one arrives as a client
# disconnect, which raises CancelledError into the streaming generator and
# cancels the pipeline task with it (see `_finalize_with_progress`'s
# `finally`), so pressing stop really does stop the work rather than just
# closing the window on it.
#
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


def _attempt_models(model: str) -> List[str]:
    """Which model each attempt of a streamed call uses.

    A reasoning model can spend its whole token budget on hidden
    "thinking" and never reach an answer — measured directly against the
    catalog default on the `prezentare` prompt, which produced 17.5k
    characters of reasoning and zero content on one run and answered
    normally on the next. That is the literal meaning of "sometimes it
    doesn't load", and a plain retry is the honest fix for it: nothing
    about the request was wrong, the model just didn't finish.

    The last attempt switches to the model measured reliable for bounded
    calls, exactly as a subagent's does (see `services/agents.call`).
    Before that existed, the streamed call was the only call in the
    harness without the fallback — and it is the one that matters most,
    since nothing downstream runs without it. Measured: the catalog
    default returned the tool-call arguments `"{}"` for the quiz plan on
    both attempts, so the whole generation failed on a model that answers
    other prompts fine."""
    models = [model] * EMPTY_RESPONSE_ATTEMPTS
    fallback = agents.structured_model()
    if settings_store.get_agent_settings()["fallback_model"] and model != fallback:
        models[-1] = fallback
    return models


async def _streamed_call(
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    tool: Optional[dict],
    accept: Optional[Callable[[str], bool]] = None,
):
    """Runs one streamed model call, with retries, and reports it.

    Yields NDJSON event bytes for everything the UI shows while the call
    is in flight (`generating`, `thinking`, `delta`, `retrying`) and then,
    exactly once, the raw answer as a `str` — the same "bytes pass
    straight through, the single non-bytes item is the result" convention
    `_finalize_with_progress` below uses.

    Shared by the two endpoints that stream a model call: generating
    material from a topic, and revising material that already exists. The
    retry/fallback behaviour is identical for both and lives here once.

    `accept` extends "was there an answer at all?" to "was the answer
    usable?", for a caller that can tell cheaply. The refine endpoint
    passes one, because its whole answer is a single structured artifact
    and parsing it is the only way to know: measured against the live
    endpoint, a run that burned 23k tokens of hidden reasoning returned
    JSON with no slides in it, and the identical request answered
    correctly on the next attempt — the same failure the empty-response
    retry exists for, wearing a different hat. Generation passes none: its
    parse happens inside `finalize`, tens of model calls later, and
    retrying from here would mean re-running the whole pipeline."""
    models = _attempt_models(model)
    raw_text = ""
    for attempt, attempt_model in enumerate(models):
        if attempt > 0:
            yield _ndjson(
                {
                    "phase": "retrying",
                    "attempt": attempt + 1,
                    "of": len(models),
                    "model": attempt_model,
                    "fallback": attempt_model != model,
                }
            )
        raw_text = ""
        yield _ndjson({"phase": "generating"})
        # A tool call is forced only on models empirically verified to
        # handle one (see services/catalog.supports_tools); everything
        # else runs the free-text path and is parsed out of prose.
        wanted = tool if (tool and supports_tools(attempt_model)) else None
        chat = _stream_chat(
            attempt_model, system_prompt, user_prompt, temperature, max_tokens, tool=wanted
        )
        async for kind, text in chat:
            if kind == "reasoning":
                yield _ndjson({"phase": "thinking", "text": text})
            else:
                raw_text += text
                yield _ndjson({"phase": "delta", "text": text})
        if _has_content(raw_text) and (accept is None or accept(raw_text)):
            break
    yield raw_text


async def _finalize_with_progress(skill, raw_text: str, ctx: GenerationContext, queue: asyncio.Queue):
    """Runs `skill.finalize` while forwarding everything the agents report
    plus a `processing` heartbeat, then yields the FinalizeResult itself.

    Finalizing is where the whole multi-agent fan-out happens — a slide
    agent per slide, its subagents, every sandboxed render. That is
    legitimately minutes of work, and before agents reported anything it
    emitted a bare "still working" tick, which is indistinguishable from
    a hang. The heartbeat says how long it has been going and the agent
    events say what is actually happening, which is what the teacher
    needs in order to decide whether to wait or press ⏹.

    No budget. There was one, then a stall threshold, and both could end a
    generation that nobody had asked to end — the deciding argument being
    that this stage runs *after* the model has already produced the plan,
    so aborting here throws away everything that has been paid for. If it
    hangs, the ⏹ button is right there, and the `finally` below is what
    makes it mean something: cancelling the task stops the agents rather
    than orphaning them."""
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
            try:
                # The only `wait_for` left in the generation path, and it
                # is not a deadline: it is how often this loop wakes up to
                # forward agent events and the heartbeat. A timeout here
                # means "nothing finished in the last quarter second",
                # which is the normal case.
                result = await asyncio.wait_for(asyncio.shield(task), timeout=POLL_SECONDS)
            except asyncio.TimeoutError:
                continue
            for event in drain():
                yield event
            logger.info("post-processing finished in %.0fs", loop.time() - started)
            yield result
            return
    finally:
        # Reached on a client disconnect (the ⏹ button) as well as on a
        # normal finish — which is what stops the fan-out instead of
        # leaving a dozen model calls running for nobody.
        if not task.done():
            logger.info("post-processing cancelled after %.0fs", loop.time() - started)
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
                deck=req.deck(subject),
                model=main["model"],
                requested_model=req.model,
                system_prompt=system_prompt,
                pipeline=pipeline,
                trace=agents.Trace(emit=queue.put_nowait),
            )

            user_prompt = skill.prompt_builder(ctx)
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

            raw_text = ""
            async for event in _streamed_call(
                main["model"],
                system_prompt,
                user_prompt,
                main["temperature"],
                main["max_tokens"],
                wanted_tool,
            ):
                if isinstance(event, bytes):
                    yield event
                else:
                    raw_text = event

            if not _has_content(raw_text):
                yield _error_event(HarnessError(E_EMPTY_RESPONSE), skill=req.content_type)
                return

            # The generator yields NDJSON bytes to pass straight through
            # (the progress ticks and every agent event) and, exactly once
            # at the end, the FinalizeResult itself.
            try:
                finalized = None
                async for event in _finalize_with_progress(skill, raw_text, ctx, queue):
                    if isinstance(event, bytes):
                        yield event
                    else:
                        finalized = event
                if finalized is None:
                    raise HarnessError(E_UNKNOWN, detail="finalize produced no result")
            except ValueError as exc:
                yield _error_event(_harness_error(exc), skill=skill.id)
                return

            saved, display = None, None
            try:
                saved = storage.save_file(
                    settings_store.get_save_subfolder(), req.topic, skill.id, skill.extension, finalized.save_bytes
                )
                display = storage.display_path(saved)
            except (ValueError, OSError) as exc:
                yield _error_event(HarnessError(E_SAVE_FAILED, detail=str(exc)), phase="save_error")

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
        except HarnessError as exc:
            yield _error_event(exc)
        except Exception as exc:  # noqa: BLE001 — classified by _unexpected_error, never swallowed
            yield _error_event(_unexpected_error(exc))

    return StreamingResponse(events(), media_type="application/x-ndjson")


@router.post("/api/refine/stream")
async def refine_stream(req: RefineRequest):
    """Revise the material the teacher is looking at, from one sentence.

    Streams the same NDJSON phases a generation does (so the editor can
    reuse the thinking/progress UI it already has) and ends with a `done`
    event carrying the *new artifact* rather than a saved file. Saving
    stays the teacher's next action: nothing on disk changes until they
    press the editor's own save button, which means a follow-up that got
    it wrong costs nothing but a re-read."""

    async def events():
        try:
            yield _ndjson({"phase": "connecting"})
            spec = refine.spec(req.content_type)
            if spec is None:
                raise HarnessError(E_REFINE_UNSUPPORTED, detail=req.content_type)

            config = agents.resolve(refine.ROLE, req.model)
            if not config.enabled:
                raise HarnessError(E_REFINE_OFF)

            subject = subjects.resolve(req.subject_id, req.subject)
            options = style_options.resolve({}, subject.style)
            system_prompt = _system_prompt(req.grade, subject, options, req.content_type)
            user_prompt = refine.user_prompt(
                spec, req.artifact, req.instruction, req.history, req.topic
            )

            yield _ndjson(
                {
                    "phase": "pipeline",
                    "enabled": True,
                    "skill": req.content_type,
                    "subject": {"id": subject.id, "label": subject.label},
                    "model": config.model,
                    "stage": "refine",
                }
            )

            # Parsed inside the retry loop rather than after it, so an
            # answer that came back unreadable gets the second attempt
            # (and the fallback model) instead of costing the teacher the
            # whole request — see `_streamed_call`'s `accept`.
            parsed: Optional[dict] = None
            parse_error = ""

            def accept(raw: str) -> bool:
                nonlocal parsed, parse_error
                try:
                    parsed = spec.parse(raw, req.artifact)
                    return True
                except ValueError as exc:  # RefineError and anything json raises
                    parse_error = str(exc)
                    return False

            raw_text = ""
            async for event in _streamed_call(
                config.model,
                system_prompt,
                user_prompt,
                config.temperature,
                config.max_tokens,
                spec.tool,
                accept=accept,
            ):
                if isinstance(event, bytes):
                    yield event
                else:
                    raw_text = event

            if parsed is None:
                # Two different failures, and the teacher can act on the
                # difference: nothing came back at all, or something came
                # back that wasn't the material.
                spec_error = E_EMPTY_RESPONSE if not _has_content(raw_text) else E_REFINE_PARSE
                detail = parse_error if spec_error is E_REFINE_PARSE else None
                yield _error_event(HarnessError(spec_error, detail=detail), skill=req.content_type)
                return

            result = parsed
            summary = result.pop("summary", [])
            yield _ndjson(
                {
                    "phase": "done",
                    # The revised artifact, in the save-edit envelope.
                    "artifact": result,
                    # What the model says it changed, so the teacher has
                    # something to check against without re-reading the
                    # whole deck.
                    "summary": summary,
                    "model": config.model,
                }
            )
        except asyncio.CancelledError:
            raise
        except HarnessError as exc:
            yield _error_event(exc)
        except Exception as exc:  # noqa: BLE001 — classified by _unexpected_error, never swallowed
            yield _error_event(_unexpected_error(exc))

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
