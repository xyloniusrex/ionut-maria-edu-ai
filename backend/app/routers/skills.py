from fastapi import APIRouter

from .. import skills

router = APIRouter()


@router.get("/api/skills")
def list_skills():
    return {"skills": [s.manifest() for s in skills.all()]}
