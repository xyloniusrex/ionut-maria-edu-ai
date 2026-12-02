"""Shared shapes for the plugins registry.

A `Plugin` is a self-contained export/integration hook: it declares which
artifact `kind`s it applies to (reusing the exact vocabulary skills expose,
not a second taxonomy) and a settings schema the generic settings UI can
render, and exposes an `after_save` hook the harness calls once an artifact
is saved. Adding a new backend integration (Google Classroom, PDF export,
email-to-parent, ...) means adding one module here — nothing in the
generation pipeline needs to change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, FrozenSet, List, Optional


@dataclass(frozen=True)
class SettingsField:
    key: str
    label: str
    kind: str  # "text" | "password" | "textarea"
    placeholder: str = ""
    help: str = ""


@dataclass(frozen=True)
class SavedArtifact:
    path: Path
    skill_id: str
    kind: str
    topic: str
    display_path: Optional[str]


@dataclass(frozen=True)
class PluginResult:
    label: str
    ok: bool
    url: Optional[str] = None
    detail: Optional[str] = None
    code: Optional[str] = None  # an errors.py ErrorSpec.code, set only when ok is False


IsConfigured = Callable[[], bool]
AfterSave = Callable[[SavedArtifact], Awaitable[Optional[PluginResult]]]


@dataclass(frozen=True)
class Plugin:
    id: str
    label: str
    description: str
    accepts: FrozenSet[str]
    settings_schema: List[SettingsField] = field(default_factory=list)
    is_configured: IsConfigured = lambda: False
    after_save: AfterSave = None  # type: ignore[assignment]

    def manifest(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "accepts": sorted(self.accepts),
            "configured": self.is_configured(),
            "settings_schema": [
                {"key": f.key, "label": f.label, "kind": f.kind, "placeholder": f.placeholder, "help": f.help}
                for f in self.settings_schema
            ],
        }
