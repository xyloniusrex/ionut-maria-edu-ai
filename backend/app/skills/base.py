"""Shared shapes for the skills registry.

A `Skill` is a self-contained content-generation recipe: a prompt builder,
sampling params, and the logic to turn raw model output into something
savable and something the UI can render. Deliberately absent: any field for
a system prompt. The safety/pedagogy base prompt (`services.prompts.
base_system_prompt` + `with_custom_style`) is a harness-level invariant that
every request goes through once, outside skill code — a skill has no way to
see or override it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Awaitable, Callable, FrozenSet, Optional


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


PromptBuilder = Callable[[int, str, str], str]
Finalizer = Callable[[str], Awaitable[FinalizeResult]]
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

    def manifest(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "emoji": self.emoji,
            "description": self.description,
            "kind": self.kind,
            "grades": sorted(self.grades) if self.grades else None,
        }
