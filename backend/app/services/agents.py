"""The agent registry: every distinct model call the harness makes, named,
described, and individually tunable from Settings.

Before this module there were four hardcoded "subagent" call sites
(`diagram_subagent`, `text_illustrator`, `free_drawing`, and the main
streamed call in `routers/generate.py`), each with its own copy of the
same six decisions — which model, what temperature, how many tokens, force
a tool call or not, how long to wait, what to do when it fails. Pinned
constants in four files meant the teacher could tune none of it, and the
reason behind each number lived only in a comment next to it.

So: one `AgentRole` per call, in one list, with the measured default and
the reason for it; one `call()` that performs any of them; and a
`settings_store` section ("agents") where each role's model, temperature
and on/off switch can be changed without touching code.

Two kinds of role, both here:

  - stage "plan" — the single *streamed* call the teacher watches arrive
    token by token. One per skill (`PLAN_ROLE_BY_SKILL`); it produces the
    plan, not the final material, when the pipeline is on.
  - every other stage ("write", "visual", "review") — the subagents the
    per-slide / per-section / per-question agents fan out to, run through
    `call()` with bounded concurrency.

The vocabulary matters because it is what the UI shows: an *agent* is the
orchestrator for one unit of work (one slide, one section, one question);
its *subagents* are the roles it calls. See `deck_pipeline`,
`text_pipeline` and `quiz_pipeline` for the three orchestrators.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from ..nvidia_client import get_async_client
from . import settings_store
from .catalog import supports_tools
from .json_extract import extract_json

logger = logging.getLogger(__name__)

# "main" means: whatever model the teacher picked for this generation (or
# the per-subject model override). Used for every role that writes prose a
# child will read, so the picker in the sidebar still means something.
MAIN = "main"

# The model every *structured* role defaults to, for the reason recorded in
# `catalog.py`'s docstring: on bounded JSON-shaped work under a forced tool
# call it answered in seconds and never spiralled into hidden reasoning,
# which the catalog default demonstrably does. Not the teacher's choice,
# because this call's output is a spec, not content.
#
# This is now only the built-in answer: `structured_model()` prefers the
# model finder's measured pick (services/model_finder.py), and roles
# default to the `AUTO_STRUCTURED` sentinel so they follow it.
STRUCTURED = "nvidia/nemotron-3-ultra-550b-a55b"

# A role model meaning "whatever `structured_model()` says right now".
AUTO_STRUCTURED = "structured"


def structured_model() -> str:
    """The model for structured roles and the fallback attempt: the most
    predictable model the finder measured on this key, else `STRUCTURED`."""
    from . import model_finder

    return model_finder.recommended("fallback") or STRUCTURED

# The ceiling for `call`'s budget growth after an attempt that spent its
# whole budget thinking. Only reached by a call that already failed that
# way twice; an ordinary call never asks for more than its role's own
# max_tokens.
MAX_GROWN_BUDGET = 16384


class AgentError(RuntimeError):
    """A subagent call that produced nothing usable. Every pipeline treats
    this as "that unit degrades" (no diagram, keep the planned text,
    skip the review), never as a failed generation — which is why it is
    its own type and not a HarnessError."""


@dataclass(frozen=True)
class AgentRole:
    id: str
    label: str
    description: str
    stage: str  # "plan" | "write" | "visual" | "review"
    skills: tuple  # skill ids this role serves — UI grouping only
    default_model: str
    default_temperature: float
    default_max_tokens: int
    default_enabled: bool = True
    # A required role cannot be switched off: without it the pipeline has
    # no output at all (a slide with no text is not a degraded slide).
    required: bool = False

    def manifest(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "stage": self.stage,
            "skills": list(self.skills),
            "required": self.required,
            "defaults": {
                "enabled": self.default_enabled,
                "model": self.default_model,
                "temperature": self.default_temperature,
                "max_tokens": self.default_max_tokens,
            },
        }


ROLES: List[AgentRole] = [
    # --- plan stage: the streamed call, one per skill --------------------
    AgentRole(
        id="deck_architect",
        label="Arhitect de prezentare",
        description=(
            "Prima trecere, cea pe care o vezi scrisă live: împarte subiectul în slide-uri, "
            "dă fiecăruia un titlu, un rol pedagogic și 2-3 idei de acoperit. Nu scrie încă textul "
            "final — doar planul după care lucrează apoi agenții de slide."
        ),
        stage="plan",
        skills=("prezentare",),
        default_model=MAIN,
        default_temperature=0.5,
        # Not smaller than the single-call prompt's old budget (10240):
        # the plan itself is short, but a reasoning model spends most of
        # this on hidden `reasoning_content` before writing anything, and
        # running out there returns an empty response (see catalog.py).
        default_max_tokens=10240,
        required=True,
    ),
    AgentRole(
        id="text_planner",
        label="Arhitect de lecție / poveste",
        description=(
            "Împarte lecția sau povestea în secțiuni (introducere, noțiune, exemplu, încheiere), "
            "fiecare cu ce trebuie să conțină. Textul propriu-zis îl scriu apoi agenții de secțiune."
        ),
        stage="plan",
        skills=("lectie", "poveste"),
        default_model=MAIN,
        default_temperature=0.6,
        default_max_tokens=6144,
        required=True,
    ),
    AgentRole(
        id="quiz_planner",
        label="Arhitect de quiz",
        description=(
            "Decide ce verifică fiecare întrebare (ce noțiune, ce nivel de dificultate), "
            "ca întrebările să nu se suprapună. Întrebările în sine le scriu agenții de întrebare."
        ),
        stage="plan",
        skills=("quiz",),
        default_model=MAIN,
        default_temperature=0.4,
        default_max_tokens=4096,
        required=True,
    ),
    AgentRole(
        id="animation_planner",
        label="Arhitect de animație",
        description=(
            "Alege șablonul de animație potrivit subiectului și îi completează câmpurile. "
            "Codul animației e generat determinist din șablon, nu de model."
        ),
        stage="plan",
        skills=("animatie",),
        default_model=MAIN,
        default_temperature=0.4,
        default_max_tokens=4096,
        required=True,
    ),
    # --- write stage: one call per slide / section / question ------------
    AgentRole(
        id="slide_writer",
        label="Agent de slide — text",
        description=(
            "Scrie ideile unui singur slide, din planul arhitectului: propoziții complete, "
            "numărul de idei cerut în Setări, cu termenul cheie îngroșat. Un apel per slide, "
            "deci fiecare slide primește atenția întreagă a modelului."
        ),
        stage="write",
        skills=("prezentare",),
        default_model=MAIN,
        default_temperature=0.6,
        default_max_tokens=4096,
        required=True,
    ),
    AgentRole(
        id="slide_notes",
        label="Subagent de slide — notița profesorului",
        description=(
            "Scrie linia „> ...” a slide-ului: ce poate spune profesorul cu voce tare, "
            "o întrebare de pus clasei. Rulează doar dacă notițele sunt pornite în stilul prezentărilor."
        ),
        stage="write",
        skills=("prezentare",),
        default_model=MAIN,
        default_temperature=0.7,
        default_max_tokens=2048,
    ),
    AgentRole(
        id="slide_visual",
        label="Subagent de slide — diagramă",
        description=(
            "Decide, pentru slide-ul lui și numai pentru el, dacă o diagramă ajută — și o completează. "
            "Alege doar dintre șabloanele permise materiei (Setări → Materii)."
        ),
        stage="visual",
        skills=("prezentare",),
        default_model=AUTO_STRUCTURED,
        default_temperature=0.2,
        default_max_tokens=2048,
    ),
    AgentRole(
        id="slide_reviewer",
        label="Subagent de slide — verificare",
        description=(
            "Recitește slide-ul scris și corectează ce nu e în regulă: un calcul greșit, un termen "
            "peste nivelul clasei, o propoziție trunchiată, prea multe sau prea puține idei. "
            "Costă un apel în plus per slide, dar prinde exact greșelile care se văd în clasă."
        ),
        stage="review",
        skills=("prezentare",),
        default_model=AUTO_STRUCTURED,
        default_temperature=0.2,
        default_max_tokens=4096,
    ),
    AgentRole(
        id="text_writer",
        label="Agent de secțiune — text",
        description="Scrie o singură secțiune a lecției sau poveștii, din planul arhitectului.",
        stage="write",
        skills=("lectie", "poveste"),
        default_model=MAIN,
        default_temperature=0.7,
        default_max_tokens=4096,
        required=True,
    ),
    AgentRole(
        id="text_reviewer",
        label="Subagent de text — verificare finală",
        description=(
            "Citește lecția sau povestea asamblată și netezește trecerile dintre secțiuni, "
            "scoate repetițiile și corectează greșelile de limbă."
        ),
        stage="review",
        skills=("lectie", "poveste"),
        default_model=AUTO_STRUCTURED,
        default_temperature=0.3,
        default_max_tokens=3072,
    ),
    AgentRole(
        id="quiz_writer",
        label="Agent de întrebare",
        description=(
            "Scrie o singură întrebare din plan, cu variantele ei și cu explicația răspunsului corect."
        ),
        stage="write",
        skills=("quiz",),
        default_model=MAIN,
        default_temperature=0.5,
        default_max_tokens=3072,
        required=True,
    ),
    AgentRole(
        id="quiz_reviewer",
        label="Subagent de quiz — verificare răspunsuri",
        description=(
            "Verifică, întrebare cu întrebare, că răspunsul marcat drept corect este chiar corect "
            "și că celelalte variante sunt clar greșite — cea mai utilă verificare a unui quiz."
        ),
        stage="review",
        skills=("quiz",),
        default_model=AUTO_STRUCTURED,
        default_temperature=0.1,
        default_max_tokens=2048,
    ),
    # --- illustration roles shared by several skills ---------------------
    AgentRole(
        id="text_illustrator",
        label="Subagent de ilustrație (lecție/poveste)",
        description=(
            "Decide dacă lecția sau povestea are nevoie de o ilustrație și alege șablonul ei."
        ),
        stage="visual",
        skills=("lectie", "poveste"),
        default_model=AUTO_STRUCTURED,
        default_temperature=0.2,
        default_max_tokens=2048,
    ),
    AgentRole(
        id="free_drawer",
        label="Subagent de desen liber",
        description=(
            "Scrie singur codul matplotlib pentru lucrurile pe care niciun șablon nu le poate desena "
            "(părțile unei plante, un ceas, Soarele și planetele). Codul rulează în sandbox-ul izolat."
        ),
        stage="visual",
        skills=("prezentare", "lectie", "poveste"),
        default_model=AUTO_STRUCTURED,
        default_temperature=0.3,
        default_max_tokens=3072,
    ),
    # --- the follow-up role, shared by every skill -----------------------
    AgentRole(
        id="reviser",
        label="Agent de modificări (întrebarea de după)",
        description=(
            "Primește materialul deja generat, exact cum arată pe ecran, plus ce ai cerut în clar "
            "(„slide-ul 3 e prea greu”, „adaugă un exemplu cu bani”) și îl trimite înapoi modificat, "
            "spunând ce a schimbat. Oprit, câmpul de modificări din editor dispare și materialul se "
            "schimbă numai de mână."
        ),
        stage="review",
        skills=("prezentare", "lectie", "poveste", "quiz", "animatie"),
        # The teacher's model, not the structured one: this call rewrites
        # prose a child will read, which is the line this harness draws
        # between "whose model choice is this" and "this output is a spec".
        default_model=MAIN,
        # Lower than a first draft's 0.6: a follow-up is asked to change
        # one thing and leave the rest alone, and temperature is exactly
        # what makes a model rewrite what nobody asked about.
        default_temperature=0.35,
        # The largest budget of any role, and it has to be: the answer is
        # the *whole* artifact every time (see services/refine.py on why
        # a full rewrite beats a diff), so a seven-slide deck plus a
        # reasoning model's hidden thinking both come out of this.
        default_max_tokens=14336,
    ),
]

_BY_ID: Dict[str, AgentRole] = {role.id: role for role in ROLES}

# Which plan-stage role configures the streamed call of each skill.
PLAN_ROLE_BY_SKILL: Dict[str, str] = {
    skill: role.id for role in ROLES if role.stage == "plan" for skill in role.skills
}


def role(role_id: str) -> AgentRole:
    return _BY_ID[role_id]


@dataclass(frozen=True)
class RoleConfig:
    """One role's effective settings for one generation."""

    role: AgentRole
    enabled: bool
    model: str
    temperature: float
    max_tokens: int

    @property
    def id(self) -> str:
        return self.role.id


def resolve(role_id: str, main_model: str = "") -> RoleConfig:
    """A role's effective config: code defaults, the teacher's stored
    overrides on top, and `MAIN` resolved to the model this generation is
    actually using. A role whose resolved model would be empty falls back
    to its own default rather than sending a blank model id upstream."""
    spec = _BY_ID[role_id]
    stored = settings_store.get_agent_role(role_id)

    model = str(stored.get("model") or spec.default_model).strip()
    if model == AUTO_STRUCTURED:
        model = structured_model()
    if model in (MAIN, "", "auto"):
        model = (main_model or "").strip() or (
            spec.default_model if spec.default_model != MAIN else settings_store.fallback_model()
        )

    try:
        temperature = float(stored.get("temperature", spec.default_temperature))
    except (TypeError, ValueError):
        temperature = spec.default_temperature
    try:
        max_tokens = int(stored.get("max_tokens", spec.default_max_tokens))
    except (TypeError, ValueError):
        max_tokens = spec.default_max_tokens

    enabled = True if spec.required else stored.get("enabled", spec.default_enabled) is not False

    return RoleConfig(
        role=spec,
        enabled=enabled,
        model=model,
        temperature=max(0.0, min(2.0, temperature)),
        max_tokens=max(128, min(16384, max_tokens)),
    )


# --- "this model isn't answering this step" circuit breaker ---------------

# (role_id, model) -> (consecutive failures, monotonic time of the last one).
#
# The reasoning spiral in `catalog.py` is a property of a model and a kind
# of prompt, not of one request: when the main model returns an empty
# response for `slide_writer`, it does so for *every* slide. Measured on a
# five-section lesson: two sections each burned two full attempts (~60-80s)
# before the fallback model rescued them, while the other three succeeded
# immediately — the same wasted pair of attempts would repeat on all seven
# slides of a deck.
#
# So after `_COLD_THRESHOLD` failures in a row, that role starts on the
# fallback model instead, for `_COLD_TTL` seconds. Deliberately
# time-decayed and never persisted: a model that was spiralling ten
# minutes ago deserves another chance, and the teacher's own model choice
# should not be written off by a bad afternoon.
_COLD: Dict[tuple, tuple] = {}
_COLD_TTL = 180.0
_COLD_THRESHOLD = 2


def _is_cold(role_id: str, model: str) -> bool:
    entry = _COLD.get((role_id, model))
    if not entry:
        return False
    failures, when = entry
    if time.monotonic() - when > _COLD_TTL:
        _COLD.pop((role_id, model), None)
        return False
    return failures >= _COLD_THRESHOLD


def _note_failure(role_id: str, model: str) -> None:
    failures, _when = _COLD.get((role_id, model), (0, 0.0))
    _COLD[(role_id, model)] = (failures + 1, time.monotonic())


def _note_success(role_id: str, model: str) -> None:
    _COLD.pop((role_id, model), None)


# --- progress reporting --------------------------------------------------


EventSink = Callable[[dict], None]


@dataclass
class Trace:
    """Where an agent's progress goes. `emit` is fire-and-forget: it hands
    one event to the NDJSON stream the teacher is watching (see
    `routers/generate.py`), and a pipeline that runs without a UI attached
    simply passes a no-op.

    `agent`/`label` identify the *unit* being worked on ("slide-3",
    "Slide 3 · Ciclul apei"), so the UI can group every subagent step
    under the agent that made it."""

    emit: EventSink = lambda event: None
    agent: str = ""
    label: str = ""
    extra: dict = field(default_factory=dict)

    def child(self, agent: str, label: str) -> "Trace":
        return Trace(emit=self.emit, agent=agent, label=label, extra=dict(self.extra))

    def event(self, step: str, status: str, **fields) -> None:
        payload = {
            "phase": "agent",
            "agent": self.agent,
            "label": self.label,
            "step": step,
            "status": status,
            **self.extra,
            **fields,
        }
        try:
            self.emit(payload)
        except Exception:  # noqa: BLE001 — telemetry must never break a generation
            logger.debug("agent event sink failed", exc_info=True)


NULL_TRACE = Trace()


# --- the one call --------------------------------------------------------


async def call(
    role_id: str,
    system: str,
    user: str,
    *,
    main_model: str = "",
    tool: Optional[dict] = None,
    trace: Trace = NULL_TRACE,
    step: str = "",
    attempts: Optional[int] = None,
    check: Optional[Callable[[str], None]] = None,
) -> str:
    """Runs one subagent call and returns its raw text (a forced tool
    call's JSON arguments, or the message content).

    `check`, when given, is run on every non-empty answer inside the
    retry loop and raises `ValueError` for one that cannot be used. Such
    an answer is a failed attempt like an empty one — retried, then given
    to the fallback model — instead of being returned as a success the
    caller then has to quietly throw away.

    Raises `AgentError` — never anything else — when the call fails every
    attempt, so a caller can degrade that one unit of work without
    wrapping every invocation in a bare `except`. Emits start/ok/fail
    events on `trace` with the elapsed time, which is what makes a
    30-call generation legible instead of a long silence.
    """
    config = resolve(role_id, main_model)
    step = step or config.role.stage
    pipeline = settings_store.get_agent_settings()
    total_attempts = max(1, attempts if attempts is not None else int(pipeline["retries"]) + 1)

    # Which model each attempt uses. The configured retries all go to the
    # role's own model; then, unless turned off, one extra attempt goes to
    # the model measured reliable for bounded calls. This is the fix for a
    # failure that retrying cannot touch: a reasoning model that spends
    # its whole token budget "thinking" returns an empty response every
    # time, with the same prompt and the same settings (see catalog.py),
    # and five per-slide writers failing that way in a row is a visibly
    # poorer deck. The teacher's chosen model still writes everything it
    # can; it just stops being the only option.
    fallback_model = structured_model()
    use_fallback = attempts is None and pipeline["fallback_model"] and config.model != fallback_model
    cold = use_fallback and _is_cold(role_id, config.model)
    if cold:
        attempt_models = [fallback_model] * total_attempts
    else:
        attempt_models = [config.model] * total_attempts
        if use_fallback:
            attempt_models.append(fallback_model)

    trace.event(
        step,
        "start",
        role=role_id,
        role_label=config.role.label,
        model=attempt_models[0],
        # Says out loud that the teacher's model was skipped for this
        # step, and why — the alternative is a deck that quietly used a
        # different model with no trace of it anywhere.
        cold=cold,
    )
    started = time.monotonic()
    last_error: Optional[Exception] = None
    # Grows when an attempt comes back empty *because it hit the limit*:
    # a reasoning model that spent the whole budget thinking will do so
    # again with the same budget (measured: three identical empty
    # attempts in a row), so retrying unchanged only burns time. Doubling
    # gives the retry room to finish its thinking and still answer.
    budget = config.max_tokens

    for attempt, attempt_model in enumerate(attempt_models):
        try:
            # No deadline, like every other call in a generation: a
            # subagent that is slow is still working, and the only stop is
            # the teacher's. A wedged call is reached by cancellation when
            # they press ⏹, not by a clock here.
            client = get_async_client()
            kwargs: dict = {}
            if tool is not None and supports_tools(attempt_model):
                kwargs["tools"] = [tool]
                kwargs["tool_choice"] = {
                    "type": "function",
                    "function": {"name": tool["function"]["name"]},
                }
            response = await client.chat.completions.create(
                model=attempt_model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=config.temperature,
                max_tokens=budget,
                **kwargs,
            )
            choice = response.choices[0]
            message = choice.message
            raw = (
                message.tool_calls[0].function.arguments
                if getattr(message, "tool_calls", None)
                else (message.content or "")
            )
            if not raw.strip():
                # Same failure mode the main call retries for (see
                # EMPTY_RESPONSE_ATTEMPTS in routers/generate.py): a
                # reasoning model can spend its whole budget thinking.
                if choice.finish_reason == "length":
                    spent = budget
                    budget = min(budget * 2, MAX_GROWN_BUDGET)
                    raise AgentError(f"răspuns gol (toți cei {spent} tokeni s-au dus pe gândire)")
                raise AgentError("răspuns gol")
            if check is not None:
                check(raw)
            _note_success(role_id, attempt_model)
            elapsed = round(time.monotonic() - started, 1)
            trace.event(
                step,
                "ok",
                role=role_id,
                role_label=config.role.label,
                seconds=elapsed,
                model=attempt_model,
                # Worth surfacing: the teacher picked a model and this
                # call quietly used another one because theirs wouldn't
                # answer. Silence there is how "the app ignores my model
                # choice" starts.
                fallback=attempt_model != config.model,
            )
            return raw
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — normalized into AgentError below
            last_error = exc
            _note_failure(role_id, attempt_model)
            logger.info(
                "agent %s attempt %d/%d on %s failed: %s",
                role_id, attempt + 1, len(attempt_models), attempt_model, exc,
            )

    elapsed = round(time.monotonic() - started, 1)
    trace.event(
        step, "fail", role=role_id, role_label=config.role.label, seconds=elapsed, detail=str(last_error)[:200]
    )
    raise AgentError(f"{role_id}: {last_error}")


async def call_json(
    role_id: str,
    system: str,
    user: str,
    *,
    validate: Optional[Callable[[dict], None]] = None,
    **kwargs,
) -> dict:
    """`call`, parsed as JSON. A model that wrapped its JSON in prose is
    handled by `json_extract`. Unparseable JSON — and, with `validate`,
    JSON the caller cannot use (`validate` raises `ValueError`) — is a
    failed attempt inside `call`'s retry loop, so it is retried and only
    reported "ok" once an answer actually passes."""

    def check(raw: str) -> None:
        try:
            data = extract_json(raw)
        except ValueError as exc:
            raise AgentError(f"JSON invalid ({exc})") from exc
        if validate is not None:
            validate(data)

    raw = await call(role_id, system, user, check=check, **kwargs)
    return extract_json(raw)


def main_call_config(skill_id: str, requested_model: str, fallback_temperature: float, fallback_max_tokens: int) -> dict:
    """The streamed call's effective settings for `skill_id`.

    `routers/generate.py` used to read `skill.temperature` and
    `skill.max_tokens` straight off the frozen Skill dataclass, which made
    them the only two sampling numbers in the harness a teacher could not
    change. Now the skill's values are the *fallback* and the plan role's
    stored config wins — one less constant that needs a code edit to
    tune."""
    plan_role = PLAN_ROLE_BY_SKILL.get(skill_id)
    if not plan_role:
        return {
            "model": requested_model,
            "temperature": fallback_temperature,
            "max_tokens": fallback_max_tokens,
            "role": None,
        }
    config = resolve(plan_role, requested_model)
    return {
        "model": config.model,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "role": plan_role,
    }


def pipeline_enabled(skill_id: str = "") -> bool:
    """Whether the multi-agent pipeline runs at all. Off, every skill falls
    back to exactly the single-call behaviour this app had before agents
    existed — kept working, not just kept in git history, because it is
    both the fast path and the fallback when NVIDIA is rate-limiting."""
    pipeline = settings_store.get_agent_settings()
    if not pipeline["pipeline"]:
        return False
    if skill_id and skill_id in pipeline["skills_off"]:
        return False
    return True


def concurrency() -> int:
    return int(settings_store.get_agent_settings()["max_parallel"])


def gate() -> asyncio.Semaphore:
    """A fresh semaphore sized to the configured concurrency. One per
    pipeline run, not a module-level singleton: the limit exists to stay
    under NVIDIA's per-minute rate limit for *this* generation's fan-out,
    and a shared one would silently serialize two teachers' generations
    (and would pin the value read at import time)."""
    return asyncio.Semaphore(max(1, concurrency()))


def manifest() -> dict:
    """Everything the Settings UI needs to render the agent panel."""
    return {
        "roles": [r.manifest() for r in ROLES],
        "stored": {r.id: settings_store.get_agent_role(r.id) for r in ROLES},
        "pipeline": settings_store.get_agent_settings(),
        "pipeline_defaults": settings_store.AGENT_DEFAULTS,
        "plan_role_by_skill": PLAN_ROLE_BY_SKILL,
        "model_choices": [
            {"value": MAIN, "label": "Modelul ales la generare"},
            {
                "value": AUTO_STRUCTURED,
                "label": f"Cel mai de încredere, găsit automat (acum: {structured_model()})",
            },
        ],
    }
