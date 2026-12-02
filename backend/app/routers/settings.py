from typing import Dict, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from .. import plugins
from ..services import settings_store

router = APIRouter()


class SettingsUpdate(BaseModel):
    provider: Optional[dict] = None
    pedagogy: Optional[dict] = None
    save: Optional[dict] = None
    plugins: Optional[Dict[str, dict]] = None


def _masked_plugin_values(plugin) -> dict:
    """Mirrors every declared field, but a "password" field never echoes
    its raw value back — only whether one is stored."""
    stored = settings_store.get_plugin_settings(plugin.id)
    values: dict = {}
    for field in plugin.settings_schema:
        value = stored.get(field.key)
        if field.kind == "password":
            values[field.key] = {"has_value": bool(value)}
        else:
            values[field.key] = value or ""
    return values


def _snapshot() -> dict:
    provider = settings_store.get_section("provider")
    return {
        "provider": {
            "has_api_key": bool(provider.get("nvidia_api_key")),
            # The clamped value, not the raw stored one: reads self-heal to
            # MIN_MODEL_TIMEOUT_SECONDS, so echoing the raw number would
            # show a timeout the harness does not actually enforce.
            "model_timeout_seconds": settings_store.get_model_timeout_seconds(),
        },
        "pedagogy": {"custom_system_prompt": settings_store.get_custom_system_prompt() or ""},
        "save": {"subfolder": settings_store.get_save_subfolder()},
        "plugins": {
            p.id: {**p.manifest(), "values": _masked_plugin_values(p)} for p in plugins.all()
        },
    }


@router.get("/api/settings")
def read_settings():
    return _snapshot()


@router.post("/api/settings")
def write_settings(body: SettingsUpdate):
    if body.provider:
        settings_store.update_section("provider", body.provider)
    if body.pedagogy:
        settings_store.update_section("pedagogy", body.pedagogy)
    if body.save:
        settings_store.update_section("save", body.save)
    if body.plugins:
        for plugin_id, patch in body.plugins.items():
            settings_store.update_plugin_settings(plugin_id, patch)
    return _snapshot()
