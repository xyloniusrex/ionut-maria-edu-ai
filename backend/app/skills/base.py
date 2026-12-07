"""Shared shapes for the skills registry.

A `Skill` is a self-contained content-generation recipe: a prompt builder,
sampling params, and the logic to turn raw model output into something
savable and something the UI can render. Deliberately absent: any field for
a system prompt. The safety/pedagogy base prompt (`services.prompts.
base_system_prompt` + the subject/style/memory layers on top of it) is a
harness-level invariant that every request goes through once, outside skill
code — a skill has no way to see or override it.

What a skill *does* get is a `GenerationContext`: the fully resolved
request (grade, the subject with its fine-tuning applied, the effective
deck house style, the model actually being used, the assembled system
prompt) plus a `trace` to report agent progress on. Both the prompt
builder and the finalizer take it, which is what lets a skill ask for a
plan and then run a multi-agent pipeline over it (see
`services/deck_pipeline.py`) instead of being limited to one call whose
only input was three loose strings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Awaitable, Callable, FrozenSet, Optional

from ..services import agents
from ..services.subjects import ResolvedSubject


@dataclass(frozen=True)
class GenerationContext:
    """Everything resolved about one generation, handed to the skill.

    Built once per request in `routers/generate.py` and passed to both
    `prompt_builder` and `finalize`, so the prompt that goes out and the
    pipeline that consumes the answer are guaranteed to agree about what
    was asked for — the bug class that existed when `finalize` knew only
    the raw text and had to guess the rest."""

    skill_id: str
    grade: int
    topic: str
    subject: ResolvedSubject
    # The effective .pptx house style for this subject (global deck
    # settings + this subject's overrides). Only the presentation skill
    # reads it, but it is resolved centrally so the prompt and the file
    # builder cannot disagree about how many slides were asked for.
    deck: dict
    # The model subagents inherit when their role is set to "the model
    # chosen at generation time": the request's model, unless this subject
    # pins its own (Settings -> Materii -> Model).
    model: str
    requested_model: str
    # The assembled system prompt: base safety/pedagogy + subject rules +
    # tone/length/detail + the teacher's style prompt + saved memories.
    system_prompt: str
    # Whether the multi-agent pipeline is on for this skill. A skill must
    # honour it in *both* places: ask for a plan and run the pipeline when
    # true, ask for the finished material and use the single-call path
    # when false.
    pipeline: bool
    # default_factory, not a plain default: `Trace` is a mutable
    # dataclass, which dataclasses refuses as a field default.
    trace: agents.Trace = field(default_factory=lambda: agents.NULL_TRACE)


@dataclass(frozen=True)
class FinalizeResult:
    """What a skill hands back after the model has finished streaming."""

    ui_result: dict
    save_bytes: bytes


@dataclass(frozen=True)
class EditResult:
    """What a skill hands back after a teacher edits and re-saves."""

    save_bytes: bytes
    extra: dict = field(default_factory=dict)


PromptBuilder = Callable[[GenerationContext], str]
Finalizer = Callable[[str, GenerationContext], Awaitable[FinalizeResult]]
EditApplier = Callable[[dict], EditResult]


@dataclass(frozen=True)
class Skill:
    id: str
    label: str
    emoji: str
    description: str
    kind: str  # "text" | "quiz" | "presentation" | "animation" — which frontend editor mounts
    extension: str  # file extension used when saving to disk
    temperature: float
    max_tokens: int
    prompt_builder: PromptBuilder
    finalize: Finalizer
    apply_edit: EditApplier
    grades: Optional[FrozenSet[int]] = None  # metadata only; None = all grades 0-4
    # An OpenAI-format {"type": "function", "function": {...}} tool
    # definition, for skills whose output is one fixed JSON shape (quiz,
    # prezentare). Used only when the selected model is empirically
    # verified tool-capable (see services/catalog.supports_tools) — every
    # other case runs the free-text + JSON-extraction path unchanged.
    # Deliberately None for skills with no single fixed shape (animatie's
    # three-template union) or no structure at all (lectie/poveste).
    tool_schema: Optional[dict] = None
    # The same, for the *plan* call made when the multi-agent pipeline is
    # on — a plan has a different shape from a finished material, so a
    # skill that forces a tool call for one usually needs a different one
    # (or none) for the other.
    plan_tool_schema: Optional[dict] = None

    def manifest(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "emoji": self.emoji,
            "description": self.description,
            "kind": self.kind,
            "grades": sorted(self.grades) if self.grades else None,
            "plan_role": agents.PLAN_ROLE_BY_SKILL.get(self.id),
        }
