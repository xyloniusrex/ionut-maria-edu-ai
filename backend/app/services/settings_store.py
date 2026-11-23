"""Tiny persisted settings store (NVIDIA API key, custom system prompt).

Backed by a JSON file under /app/data (bind-mounted by docker-compose so it
survives container restarts). This intentionally stays a flat file instead
of a database — there's exactly one user per deployment and two settings.
"""

import json
import threading
from pathlib import Path
from typing import Optional

_LOCK = threading.Lock()
_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "settings.json"


def _read() -> dict:
    if not _PATH.exists():
        return {}
    try:
        return json.loads(_PATH.read_text())
    except (json.JSONDecodeError, OSError):
        return {}


def _write(data: dict) -> None:
    _PATH.parent.mkdir(parents=True, exist_ok=True)
    _PATH.write_text(json.dumps(data))


def get_api_key() -> Optional[str]:
    with _LOCK:
        return _read().get("nvidia_api_key") or None


def has_api_key() -> bool:
    return bool(get_api_key())


def get_custom_system_prompt() -> Optional[str]:
    with _LOCK:
        return _read().get("custom_system_prompt") or None


def get_save_subfolder() -> str:
    """Subfolder (relative to the mounted ~/Desktop) where generated files
    are saved. Empty string means directly in ~/Desktop."""
    with _LOCK:
        return _read().get("save_subfolder") or ""


DEFAULT_MODEL_TIMEOUT_SECONDS = 60


def get_model_timeout_seconds() -> int:
    """Idle timeout: if the model goes this long without sending any new
    token (content or reasoning), the generation is aborted."""
    with _LOCK:
        value = _read().get("model_timeout_seconds")
    if value is None:
        return DEFAULT_MODEL_TIMEOUT_SECONDS
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return DEFAULT_MODEL_TIMEOUT_SECONDS
    return parsed if parsed > 0 else DEFAULT_MODEL_TIMEOUT_SECONDS


def update(
    api_key: Optional[str] = None,
    custom_system_prompt: Optional[str] = None,
    clear_api_key: bool = False,
    save_subfolder: Optional[str] = None,
    model_timeout_seconds: Optional[int] = None,
) -> None:
    with _LOCK:
        data = _read()
        if clear_api_key:
            data.pop("nvidia_api_key", None)
        elif api_key:
            data["nvidia_api_key"] = api_key
        if custom_system_prompt is not None:
            data["custom_system_prompt"] = custom_system_prompt
        if save_subfolder is not None:
            data["save_subfolder"] = save_subfolder.strip()
        if model_timeout_seconds is not None:
            data["model_timeout_seconds"] = model_timeout_seconds
        _write(data)
