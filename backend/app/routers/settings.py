from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from ..services import settings_store

router = APIRouter()


class SettingsUpdate(BaseModel):
    api_key: Optional[str] = None
    custom_system_prompt: Optional[str] = None
    clear_api_key: bool = False
    save_subfolder: Optional[str] = None
    model_timeout_seconds: Optional[int] = None


def _snapshot() -> dict:
    return {
        "has_api_key": settings_store.has_api_key(),
        "custom_system_prompt": settings_store.get_custom_system_prompt() or "",
        "save_subfolder": settings_store.get_save_subfolder(),
        "model_timeout_seconds": settings_store.get_model_timeout_seconds(),
    }


@router.get("/api/settings")
def read_settings():
    return _snapshot()


@router.post("/api/settings")
def write_settings(body: SettingsUpdate):
    settings_store.update(
        api_key=body.api_key.strip() if body.api_key else None,
        custom_system_prompt=body.custom_system_prompt,
        clear_api_key=body.clear_api_key,
        save_subfolder=body.save_subfolder,
        model_timeout_seconds=body.model_timeout_seconds,
    )
    return _snapshot()
