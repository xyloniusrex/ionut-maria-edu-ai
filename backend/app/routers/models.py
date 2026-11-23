from fastapi import APIRouter

from ..nvidia_client import get_client
from ..services.catalog import CURATED_MODELS

router = APIRouter()


@router.get("/api/models")
def list_models():
    live_ids = None
    try:
        client = get_client()
        live = client.models.list()
        live_ids = sorted({m.id for m in live.data})
    except Exception:
        live_ids = None

    return {"models": CURATED_MODELS, "live_available": live_ids}
