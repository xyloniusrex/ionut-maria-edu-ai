"""Persisted settings store, sectioned by concern.

Backed by a JSON file under /app/data (bind-mounted by docker-compose so it
survives container restarts). Stays a flat file instead of a database —
there's exactly one user per deployment.

Sections:
  - "provider": AI provider config (NVIDIA API key, model idle timeout).
  - "pedagogy": teacher-facing style customization layered on top of the
    (non-negotiable, code-level) safety/pedagogy base prompt.
  - "save": where generated files land on the host Desktop.
  - "plugins": one namespaced dict per plugin id — shape owned entirely by
    that plugin's own `settings_schema` (see `app/plugins/`), so adding a
    new plugin never requires touching this module.

A settings.json written by the pre-sections version of this app (flat keys
like "nvidia_api_key", "github_token", ...) is migrated into this shape
automatically, once, the first time it's read.
"""

import json
import threading
from pathlib import Path
from typing import Optional

_LOCK = threading.Lock()
_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "settings.json"
_VERSION = 2
_SECTIONS = ("provider", "pedagogy", "save", "plugins")

# legacy flat key -> (section, field) or (section, plugin_id, field)
_LEGACY_KEYS = {
    "nvidia_api_key": ("provider", "nvidia_api_key"),
    "model_timeout_seconds": ("provider", "model_timeout_seconds"),
    "custom_system_prompt": ("pedagogy", "custom_system_prompt"),
    "save_subfolder": ("save", "subfolder"),
    "github_token": ("plugins", "github", "token"),
    "github_repo": ("plugins", "github", "repo"),
    "github_branch": ("plugins", "github", "branch"),
}


def _empty() -> dict:
    return {"_version": _VERSION, "provider": {}, "pedagogy": {}, "save": {}, "plugins": {}}


def _migrate_legacy(data: dict) -> dict:
    migrated = _empty()
    for key, dest in _LEGACY_KEYS.items():
        if key not in data or data[key] in (None, ""):
            continue
        value = data[key]
        if len(dest) == 2:
            section, field = dest
            migrated[section][field] = value
        else:
            section, plugin_id, field = dest
            migrated[section].setdefault(plugin_id, {})[field] = value
    return migrated


def _read() -> dict:
    if not _PATH.exists():
        return _empty()
    try:
        data = json.loads(_PATH.read_text())
    except (json.JSONDecodeError, OSError):
        return _empty()
    if data.get("_version") != _VERSION:
        data = _migrate_legacy(data)
        _write(data)
    for section in _SECTIONS:
        data.setdefault(section, {})
    return data


def _write(data: dict) -> None:
    _PATH.parent.mkdir(parents=True, exist_ok=True)
    _PATH.write_text(json.dumps(data, ensure_ascii=False))


def get_section(name: str) -> dict:
    with _LOCK:
        return dict(_read().get(name, {}))


def update_section(name: str, patch: dict) -> dict:
    """Shallow-merges `patch` into section `name`. A field set to "" is how
    callers clear a value (e.g. a cleared API key) — stored as empty rather
    than removed, which is equivalent for every truthiness check this app
    does, and simpler than tracking "clear" as a separate signal."""
    if name == "provider" and "model_timeout_seconds" in patch and patch["model_timeout_seconds"] is not None:
        patch = {**patch, "model_timeout_seconds": _clamp_timeout(patch["model_timeout_seconds"])}
    with _LOCK:
        data = _read()
        section = data.setdefault(name, {})
        section.update(patch)
        _write(data)
        return dict(section)


def get_plugin_settings(plugin_id: str) -> dict:
    with _LOCK:
        return dict(_read().get("plugins", {}).get(plugin_id, {}))


def update_plugin_settings(plugin_id: str, patch: dict) -> dict:
    with _LOCK:
        data = _read()
        plugin_section = data.setdefault("plugins", {}).setdefault(plugin_id, {})
        plugin_section.update(patch)
        _write(data)
        return dict(plugin_section)


# --- convenience wrappers, call-site ergonomics only ---

DEFAULT_MODEL_TIMEOUT_SECONDS = 60
# Timed the default model directly against the live NVIDIA endpoint: time-
# to-first-token ~0.5s, worst inter-chunk gap ~1.6s across several content
# types. Anything near that is a false "timeout" (E_IDLE_TIMEOUT) waiting
# to happen the moment the network blips or a slower model is picked — 20s
# is a floor, not a recommendation; the UI still suggests 60s.
MIN_MODEL_TIMEOUT_SECONDS = 20


def _clamp_timeout(value) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return DEFAULT_MODEL_TIMEOUT_SECONDS
    return max(parsed, MIN_MODEL_TIMEOUT_SECONDS)


def get_api_key() -> Optional[str]:
    return get_section("provider").get("nvidia_api_key") or None


def has_api_key() -> bool:
    return bool(get_api_key())


def get_custom_system_prompt() -> Optional[str]:
    return get_section("pedagogy").get("custom_system_prompt") or None


def get_save_subfolder() -> str:
    return get_section("save").get("subfolder") or ""


def get_model_timeout_seconds() -> int:
    """Idle timeout: if the model goes this long without sending any new
    token (content or reasoning), the generation is aborted. Clamped to
    MIN_MODEL_TIMEOUT_SECONDS on read too, so a value stored before the
    floor existed (or written directly to the JSON file) self-heals
    without needing a manual re-save."""
    value = get_section("provider").get("model_timeout_seconds")
    if value is None:
        return DEFAULT_MODEL_TIMEOUT_SECONDS
    return _clamp_timeout(value)
