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


def update(
    api_key: Optional[str] = None,
    custom_system_prompt: Optional[str] = None,
    clear_api_key: bool = False,
) -> None:
    with _LOCK:
        data = _read()
        if clear_api_key:
            data.pop("nvidia_api_key", None)
        elif api_key:
            data["nvidia_api_key"] = api_key
        if custom_system_prompt is not None:
            data["custom_system_prompt"] = custom_system_prompt
        _write(data)
