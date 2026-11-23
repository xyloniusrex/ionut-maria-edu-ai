from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from ..services import settings_store

router = APIRouter()


class SettingsUpdate(BaseModel):
    api_key: Optional[str] = None
    custom_system_prompt: Optional[str] = None
    clear_api_key: bool = False


def _snapshot() -> dict:
    return {
        "has_api_key": settings_store.has_api_key(),
        "custom_system_prompt": settings_store.get_custom_system_prompt() or "",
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
    )
    return _snapshot()
