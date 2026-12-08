"""Model finder: which NVIDIA NIM models actually work on *this* key.

`catalog.py` used to be the only source of truth, and its own docstring is
the case against that: every flag in it was measured by hand, and a
re-probe a few days later found three of nine had flipped — including a
model the app recommended that had started hanging. Hand-kept flags go
stale faster than anyone re-checks them.

So this module measures instead of remembering:

  1. GET /models lists what the key can see. Models that are plainly not
     chat models (embeddings, guards, CLIP, detectors...) are skipped by
     name, so the probe doesn't spend requests on them.
  2. Each candidate gets an *alive* probe: a tiny streamed request that
     only waits for the first token. The failure it catches is the one
     that matters most here — a model that keeps the connection open and
     never sends anything, which with no generation timeout means a
     generation that waits forever.
  3. Then, twice, the real job in miniature: one Romanian quiz question
     through a forced tool call, at the quiz writer's real token budget.
     Checked mechanically — did a tool call come back, is it the right
     shape, is the marked answer to "a + b" actually a + b, is it written
     with Romanian diacritics, did it run out of tokens thinking.

What it deliberately does NOT judge is how good the prose is. That is a
pedagogical call (`good_for` in the catalog stays hand-written); this
module only answers "does it work, how fast, how predictably".

Deadlines: generation has none, on purpose (see `nvidia_client`). A probe
is not a generation — nobody is waiting on its output, and "doesn't
answer within N seconds" is exactly the thing it exists to measure — so
every probe request here has one.

Results are stored in data/model_probe.json, tied to a fingerprint of the
key that produced them (a different key has different entitlements), and
re-measured when missing, older than `STALE_AFTER_SECONDS`, or the key
changed.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from pathlib import Path
from typing import Dict, List, Optional

import openai
from openai import AsyncOpenAI

from ..config import settings
from . import prompts, settings_store
from .json_extract import extract_json

logger = logging.getLogger(__name__)

_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "model_probe.json"

STALE_AFTER_SECONDS = 7 * 24 * 3600

# How long a model may stay silent before the alive probe calls it hung.
# The healthy models measured on this key sent a first token in well under
# ten seconds, reasoning models included (reasoning tokens count).
FIRST_TOKEN_SECONDS = 25.0
# One quiz question. The slowest *successful* subagent call measured in
# stress testing took ~130s on the fallback model.
TASK_SECONDS = 150.0
# The quiz writer's real default budget (agents.py, role "quiz_writer"),
# so "ran out of tokens thinking" here means the same thing it would in a
# real generation. Not imported: agents imports this module.
TASK_MAX_TOKENS = 3072

# Models probed at once, and how often a rate-limited request is retried.
# The free tier allows roughly 40 requests/minute; three models at a time,
# three requests each, stays under that.
CONCURRENCY = 3
RATE_LIMIT_RETRIES = 3
RATE_LIMIT_BACKOFF_SECONDS = 20.0

# Not chat models. Matched on the id, so the probe never spends a request
# on them; anything not matched is probed and the probe decides.
_NOT_CHAT = re.compile(
    r"embed|rerank|retriever|nvclip|\bclip\b|guard|safety|pii|detector|calibration|"
    r"reward|gliner|decider|topic-control|starcoder|ocr|parse|asr|tts|translate",
    re.IGNORECASE,
)

# The two sums the task probe asks for. Two different ones, so a model
# that got lucky once does not count as reliable.
_TASKS = ((7, 5), (9, 6))

_DIACRITICS = re.compile(r"[ăâîșțşţĂÂÎȘȚŞŢ]")

_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_intrebarea",
        "description": "Trimite întrebarea de quiz.",
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "options": {"type": "array", "items": {"type": "string"}},
                "correct_index": {"type": "integer"},
                "explanation": {"type": "string"},
            },
            "required": ["question", "options", "correct_index", "explanation"],
        },
    },
}

# The app's real base system prompt (what every agent of a generation
# gets before subject, style and memories are added), so a reasoning model
# has as much to think about here as it does in a real generation — a toy
# prompt made the default model look far less prone to running out of
# tokens than it is.
def _system() -> str:
    return prompts.base_system_prompt(2)

# Verdicts, best first. "works" is the only one a model is recommended on.
VERDICTS = {
    "works": "Funcționează",
    "flaky": "Instabil",
    "thinks_too_long": "Gândește prea mult",
    "wrong_answer": "Răspuns greșit",
    "broken_output": "Răspuns inutilizabil",
    "hangs": "Nu răspunde",
    "busy": "Ocupat la NVIDIA",
    "unavailable": "Indisponibil pe cheia ta",
    "not_chat": "Nu e model de chat",
    "error": "Eroare",
}


# --- storage ---------------------------------------------------------------

_cache: Optional[dict] = None
_cache_mtime: float = -1.0


def _key_fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _current_key() -> str:
    return settings_store.get_api_key() or settings.nvidia_api_key or ""


def _read() -> Optional[dict]:
    global _cache, _cache_mtime
    try:
        mtime = _PATH.stat().st_mtime
    except OSError:
        _cache, _cache_mtime = None, -1.0
        return None
    if mtime != _cache_mtime:
        try:
            _cache = json.loads(_PATH.read_text())
        except (OSError, json.JSONDecodeError):
            _cache = None
        _cache_mtime = mtime
    return _cache


def _write(data: dict) -> None:
    _PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = _PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(_PATH)


def results() -> Optional[dict]:
    """The stored probe, only if it was made with the key in use now — a
    different key can see different models."""
    data = _read()
    key = _current_key()
    if not data or not key or data.get("key") != _key_fingerprint(key):
        return None
    return data


def measured(model_id: str) -> Optional[dict]:
    data = results()
    return (data or {}).get("models", {}).get(model_id)


def recommended(kind: str) -> str:
    """"default" or "fallback" from the last probe, or "" when there is
    none (no probe yet, or a different key)."""
    return ((results() or {}).get("recommended") or {}).get(kind) or ""


def is_stale() -> bool:
    data = results()
    return data is None or time.time() - float(data.get("finished_at", 0)) > STALE_AFTER_SECONDS


# --- probes ----------------------------------------------------------------


def _client() -> AsyncOpenAI:
    return AsyncOpenAI(base_url=settings.nvidia_base_url, api_key=_current_key(), timeout=TASK_SECONDS, max_retries=0)


class _NoTokens(Exception):
    """The stream finished without a single token."""


def _classify_error(exc: Exception) -> tuple:
    """(verdict, detail) for an exception from the SDK."""
    detail = f"{type(exc).__name__}: {exc}"[:240]
    if isinstance(exc, (asyncio.TimeoutError, openai.APITimeoutError)):
        return "hangs", "nu a trimis nimic în timpul acordat"
    if isinstance(exc, _NoTokens):
        return "broken_output", "a închis răspunsul fără niciun token"
    if isinstance(exc, openai.APIStatusError):
        # Short, fixed details: NVIDIA's own 404 text names the account id.
        if exc.status_code in (401, 403):
            return "unavailable", f"HTTP {exc.status_code}: cheia nu are acces la acest model"
        if exc.status_code == 404:
            return "unavailable", "HTTP 404: modelul nu e disponibil pentru contul tău"
        if exc.status_code == 410:
            return "unavailable", "HTTP 410: model retras de NVIDIA"
        if exc.status_code in (502, 503, 504):
            return "busy", f"HTTP {exc.status_code}: NVIDIA e supraîncărcat acum; reîncearcă mai târziu"
        if exc.status_code in (400, 422):
            return "not_chat", detail
    return "error", detail


async def _with_rate_limit(make_call):
    """Runs `make_call()`, waiting and retrying on HTTP 429 — a rate limit
    is a fact about the account at this minute, not about the model."""
    for attempt in range(RATE_LIMIT_RETRIES + 1):
        try:
            return await make_call()
        except openai.RateLimitError:
            if attempt == RATE_LIMIT_RETRIES:
                raise
            await asyncio.sleep(RATE_LIMIT_BACKOFF_SECONDS * (attempt + 1))


async def _probe_alive(client: AsyncOpenAI, model: str) -> float:
    """Seconds to the first token of any kind. Raises on silence."""

    async def run() -> float:
        started = time.monotonic()
        stream = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Răspunde cu un singur cuvânt: gata."}],
            max_tokens=512,
            temperature=0.2,
            stream=True,
        )
        try:
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                extra = getattr(delta, "model_extra", None) or {}
                if delta.content or extra.get("reasoning_content") or getattr(delta, "tool_calls", None):
                    return round(time.monotonic() - started, 1)
                if chunk.choices[0].finish_reason:
                    break
        finally:
            await stream.close()
        raise _NoTokens()

    # The deadline wraps each attempt, not the retries: a rate-limit
    # backoff is the account waiting, not the model being silent.
    return await _with_rate_limit(lambda: asyncio.wait_for(run(), FIRST_TOKEN_SECONDS))


def _grade(raw: str, a: int, b: int) -> tuple:
    """(verdict, detail, diacritics) for one task answer."""
    try:
        data = extract_json(raw)
    except ValueError:
        return "broken_output", "nu e JSON", False
    if not isinstance(data, dict):
        return "broken_output", "nu e un obiect JSON", False
    question = str(data.get("question") or "").strip()
    options = [str(o).strip() for o in (data.get("options") or []) if str(o).strip()]
    try:
        correct = int(data.get("correct_index"))
    except (TypeError, ValueError):
        correct = -1
    if not question or len(options) < 2 or not (0 <= correct < len(options)):
        return "broken_output", "întrebare fără text, variante sau index corect valid", False
    text = question + " " + str(data.get("explanation") or "")
    diacritics = bool(_DIACRITICS.search(text))
    answer = re.compile(rf"(?<!\d){a + b}(?!\d)")
    if not answer.search(options[correct]):
        return "wrong_answer", f"a marcat „{options[correct][:40]}” pentru {a} + {b}", diacritics
    if sum(1 for o in options if answer.search(o)) > 1:
        return "wrong_answer", f"mai multe variante conțin {a + b}", diacritics
    return "works", "", diacritics


async def _probe_task(client: AsyncOpenAI, model: str, a: int, b: int) -> dict:
    """One quiz question for "a + b". Tries a forced tool call first; a
    model that rejects tools gets the same task as plain JSON, which is
    what the app does for such models."""
    user = (
        f"Scrie o întrebare de quiz cu 3 variante de răspuns pentru clasa a II-a. "
        f"Întrebarea cere rezultatul adunării {a} + {b}, într-o mică problemă cu obiecte "
        f"(mere, creioane, flori). Exact o variantă e corectă."
    )
    messages = [{"role": "system", "content": _system()}, {"role": "user", "content": user}]
    started = time.monotonic()
    tools = True
    try:
        response = await _with_rate_limit(
            lambda: client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=TASK_MAX_TOKENS,
                temperature=0.5,
                tools=[_TOOL],
                tool_choice={"type": "function", "function": {"name": "trimite_intrebarea"}},
            )
        )
    except openai.BadRequestError:
        tools = False
        plain = messages + [
            {
                "role": "user",
                "content": 'Răspunde DOAR cu JSON: {"question": "...", "options": ["...", "...", "..."], '
                '"correct_index": 0, "explanation": "..."}',
            }
        ]
        response = await _with_rate_limit(
            lambda: client.chat.completions.create(
                model=model, messages=plain, max_tokens=TASK_MAX_TOKENS, temperature=0.5
            )
        )
    seconds = round(time.monotonic() - started, 1)

    choice = response.choices[0]
    message = choice.message
    tool_calls = getattr(message, "tool_calls", None) or []
    raw = tool_calls[0].function.arguments if tool_calls else (message.content or "")
    reasoning = ((getattr(message, "model_extra", None) or {}).get("reasoning_content") or "")
    run = {
        "seconds": seconds,
        "tool_call": bool(tool_calls),
        "finish_reason": choice.finish_reason,
        "reasoning_chars": len(reasoning),
        "completion_tokens": getattr(response.usage, "completion_tokens", None) if response.usage else None,
    }
    if not raw.strip():
        verdict = "thinks_too_long" if choice.finish_reason == "length" else "broken_output"
        run.update(verdict=verdict, detail="răspuns gol", diacritics=False)
    else:
        verdict, detail, diacritics = _grade(raw, a, b)
        run.update(verdict=verdict, detail=detail, diacritics=diacritics)
    run["supports_tools"] = tools and bool(tool_calls)
    return run


async def _probe_model(client: AsyncOpenAI, model: str) -> dict:
    entry: Dict[str, object] = {"id": model}
    try:
        entry["first_token_seconds"] = await _probe_alive(client, model)
    except Exception as exc:  # noqa: BLE001 — every failure is a verdict
        verdict, detail = _classify_error(exc)
        entry.update(verdict=verdict, detail=detail, responsive=verdict != "hangs", supports_tools=False)
        return entry

    runs: List[dict] = []
    for a, b in _TASKS:
        # No outer deadline: the client's own timeout bounds each request,
        # and an outer one would also cut off rate-limit backoffs.
        try:
            runs.append(await _probe_task(client, model, a, b))
        except Exception as exc:  # noqa: BLE001
            verdict, detail = _classify_error(exc)
            runs.append({"verdict": verdict, "detail": detail, "seconds": None, "supports_tools": False})

    passed = [r for r in runs if r["verdict"] == "works"]
    if len(passed) == len(runs):
        verdict, detail = "works", ""
    elif passed:
        failed = next(r for r in runs if r["verdict"] != "works")
        verdict, detail = "flaky", f"{VERDICTS.get(failed['verdict'], failed['verdict'])}: {failed.get('detail', '')}"
    else:
        verdict, detail = runs[0]["verdict"], runs[0].get("detail", "")

    timed = [r["seconds"] for r in runs if r.get("seconds") is not None]
    entry.update(
        verdict=verdict,
        detail=detail,
        responsive=True,
        supports_tools=any(r.get("supports_tools") for r in runs),
        diacritics=all(r.get("diacritics") for r in passed) if passed else False,
        task_seconds=round(sum(timed) / len(timed), 1) if timed else None,
        reasoning_chars=max((r.get("reasoning_chars") or 0) for r in runs),
        runs=runs,
    )
    return entry


# How many past verdicts each model keeps, oldest first.
HISTORY_LENGTH = 5


def _trusted(model: dict) -> bool:
    """Passed the probe before this one too (or there was none). Two
    sample questions are a small test: a model measured marking
    7 + 5 = 11 in two probes passed the third by luck, and — being the
    model that "reasoned least" — was promoted to answer checker. A model
    is only *newly* recommended once it has passed twice in a row."""
    history = model.get("history") or []
    return len(history) < 2 or history[-2] == "works"


def _recommend(models: Dict[str, dict], previous: dict, curated: List[dict]) -> dict:
    """Which passing models to recommend.

    Only models a human vetted for this app's content (the curated
    catalog, best first) are recommended while any of them passes. The
    probe measures whether a model works, not how well it writes for
    children — and ranking by speed alone proved it: the first run
    recommended a small *coding* model, because it answered one sum
    fastest. Discovered models are still offered in the picker; they are
    only recommended when no curated model passes at all.

    Default: the previous one while it still passes (a re-probe never
    swaps the model over noise), else the first trusted passer in catalog
    order.

    Fallback — the model for structured steps, the quiz answer checker
    among them: the first trusted passer the catalog marks `fallback` (a
    human call, like `good_for`), else the previous fallback while it is
    still a trusted passer, else the trusted passer with the least hidden
    reasoning. "Least
    reasoning" is only the last resort because on its own it favours tiny
    models that do not reason at all. Never the default when anything
    else qualifies: a fallback that is the same model is no fallback."""
    good = {
        m["id"]: m for m in models.values()
        if m.get("verdict") == "works" and m.get("supports_tools") and m.get("diacritics")
    }
    order = [c["id"] for c in curated]
    vetted = [good[i] for i in order if i in good]
    pool = vetted or sorted(good.values(), key=lambda m: m.get("task_seconds") or 1e9)
    if not pool:
        return {"default": "", "fallback": ""}
    in_pool = {m["id"] for m in pool}
    trusted = [m for m in pool if _trusted(m)] or pool

    default = previous.get("default", "")
    if default not in in_pool:
        default = trusted[0]["id"]

    # Fallback candidates: trusted, and not the default. None left means
    # the default doubles as fallback — retrying on a model with a record
    # beats handing the answer checker to one without.
    others = [m for m in trusted if m["id"] != default]
    if not others:
        return {"default": default, "fallback": default}
    other_ids = {m["id"] for m in others}
    marked = [c["id"] for c in curated if c.get("fallback") and c["id"] in other_ids]
    if marked:
        # The human mark comes first — before stability, so a poor pick
        # stored by an older version of this rule is not kept forever.
        fallback = marked[0]
    elif previous.get("fallback") in other_ids:
        fallback = previous["fallback"]
    else:
        fallback = sorted(
            others, key=lambda m: (m.get("reasoning_chars") or 0, m.get("task_seconds") or 1e9)
        )[0]["id"]
    return {"default": default, "fallback": fallback}


# --- the run ---------------------------------------------------------------

_progress: dict = {"running": False}
_task: Optional[asyncio.Task] = None


def progress() -> dict:
    return dict(_progress)


def candidates(live_ids: List[str]) -> List[str]:
    return sorted(m for m in live_ids if not _NOT_CHAT.search(m))


async def _run() -> None:
    key = _current_key()
    started = time.time()
    client = _client()
    _progress.update(running=True, started_at=started, done=0, total=0, current=[], error=None)
    try:
        listing = await asyncio.wait_for(client.models.list(), 20)
        live = sorted({m.id for m in listing.data})
        todo = candidates(live)
        _progress.update(total=len(todo), skipped=len(live) - len(todo))
        logger.info("model finder: probing %d of %d models", len(todo), len(live))

        gate = asyncio.Semaphore(CONCURRENCY)
        found: Dict[str, dict] = {}

        async def one(model: str) -> None:
            async with gate:
                _progress["current"] = sorted(set(_progress["current"]) | {model})
                entry = await _probe_model(client, model)
                found[model] = entry
                _progress["current"] = sorted(set(_progress["current"]) - {model})
                _progress["done"] += 1
                logger.info("model finder: %s -> %s %s", model, entry["verdict"], entry.get("detail") or "")

        await asyncio.gather(*(one(m) for m in todo))

        from .catalog import CURATED_MODELS  # lazy: catalog imports this module lazily too

        previous = results() or {}
        for model_id, entry in found.items():
            before = (previous.get("models") or {}).get(model_id) or {}
            past = before.get("history") or ([before["verdict"]] if before.get("verdict") else [])
            entry["history"] = (past + [entry["verdict"]])[-HISTORY_LENGTH:]
        recommended_models = _recommend(found, previous.get("recommended") or {}, CURATED_MODELS)
        _write(
            {
                "key": _key_fingerprint(key),
                "base_url": settings.nvidia_base_url,
                "started_at": started,
                "finished_at": time.time(),
                "live": live,
                "models": found,
                "recommended": recommended_models,
            }
        )
        logger.info("model finder: done, recommended %s", recommended_models)
    except Exception as exc:  # noqa: BLE001 — surfaced through progress()
        logger.warning("model finder failed: %s", exc)
        _progress["error"] = f"{type(exc).__name__}: {exc}"[:300]
    finally:
        _progress.update(running=False, current=[], finished_at=time.time())
        await client.close()


def start(force: bool = False) -> bool:
    """Starts a probe in the background unless one is running, there is
    no key, or (without `force`) the stored results are still fresh.
    Returns whether a probe is now running."""
    global _task
    if _task is not None and not _task.done():
        return True
    if not _current_key():
        return False
    if not force and not is_stale():
        return False
    # Marked here, not only inside `_run`: the task has not started yet
    # when the caller builds its response, and a page told "not running"
    # would never start polling.
    _progress.update(running=True, done=0, total=0, current=[], error=None)
    _task = asyncio.get_running_loop().create_task(_run())
    return True
