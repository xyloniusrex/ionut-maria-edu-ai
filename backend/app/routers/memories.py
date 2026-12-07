"""CRUD for the teacher's saved memories (see services/memories.py).

Its own router rather than a section of `/api/settings`, because every
operation here is a list operation on one record — add this, flip that one
off, delete that other one — and shoe-horning those into the settings
endpoint's shallow-merge semantics would mean the client sending the whole
list back on every keystroke, with the last writer silently winning.
"""

from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..errors import E_MEMORY_EMPTY, E_MEMORY_NOT_FOUND, HarnessError
from ..services import memories

router = APIRouter()


class MemoryCreate(BaseModel):
    text: str
    # "" = every subject. A subject id from services/subjects.py.
    subject: str = ""
    # [] = every grade; [] again is how the UI says "all", not "none".
    grades: List[int] = Field(default_factory=list)
    # [] = every content type (skill ids).
    skills: List[str] = Field(default_factory=list)


class MemoryUpdate(BaseModel):
    text: Optional[str] = None
    subject: Optional[str] = None
    grades: Optional[List[int]] = None
    skills: Optional[List[str]] = None
    enabled: Optional[bool] = None


class MemorySettingsUpdate(BaseModel):
    enabled: Optional[bool] = None
    max_in_prompt: Optional[int] = None


def _snapshot(subject: str = "", grade: Optional[int] = None) -> dict:
    return {
        "items": memories.all_memories(),
        "settings": memories.settings(),
        "stats": memories.stats(subject, grade),
        "limits": {"max_text_len": memories.MAX_TEXT_LEN, "max_items": memories.MAX_ITEMS},
    }


@router.get("/api/memories")
def list_memories(subject: str = "", grade: Optional[int] = None):
    """Every memory, plus how many of them would actually reach the prompt
    for the given subject/grade — which is the number a teacher staring at
    a list of 30 memories actually wants to know."""
    return _snapshot(subject, grade)


@router.post("/api/memories")
def create_memory(body: MemoryCreate):
    try:
        memories.add(body.text, subject=body.subject, grades=body.grades, skills=body.skills)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=HarnessError(E_MEMORY_EMPTY, detail=str(exc)).to_dict())
    return _snapshot()


@router.patch("/api/memories/{memory_id}")
def update_memory(memory_id: str, body: MemoryUpdate):
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    try:
        memories.update(memory_id, patch)
    except KeyError:
        raise HTTPException(status_code=404, detail=HarnessError(E_MEMORY_NOT_FOUND).to_dict()) from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=HarnessError(E_MEMORY_EMPTY, detail=str(exc)).to_dict())
    return _snapshot()


@router.delete("/api/memories/{memory_id}")
def delete_memory(memory_id: str):
    try:
        memories.delete(memory_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=HarnessError(E_MEMORY_NOT_FOUND).to_dict()) from None
    return _snapshot()


@router.post("/api/memories/settings")
def update_memory_settings(body: MemorySettingsUpdate):
    memories.update_settings({k: v for k, v in body.model_dump().items() if v is not None})
    return _snapshot()
