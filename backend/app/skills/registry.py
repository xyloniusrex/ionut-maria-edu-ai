from ..errors import E_UNKNOWN_SKILL, HarnessError
from .base import Skill

_REGISTRY: dict[str, Skill] = {}


def register(skill: Skill) -> None:
    _REGISTRY[skill.id] = skill


def get(skill_id: str) -> Skill:
    try:
        return _REGISTRY[skill_id]
    except KeyError:
        raise HarnessError(E_UNKNOWN_SKILL, detail=skill_id) from None


def all() -> list[Skill]:
    return list(_REGISTRY.values())
