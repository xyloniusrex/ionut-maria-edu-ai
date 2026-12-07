from fastapi import APIRouter

from ..nvidia_client import MODELS_LIST_TIMEOUT_SECONDS, get_client
from ..services.catalog import CURATED_MODELS

router = APIRouter()


@router.get("/api/models")
def list_models():
    """The curated catalog, plus whatever this account's key can actually
    see right now.

    The live lookup is strictly best-effort and on a short leash: it used
    to run on the SDK's default 600-second timeout with two retries, so a
    quiet NVIDIA endpoint could leave the model picker empty for many
    minutes with no error — and an empty picker meant the sidebar had no
    model selected at all, so the next "Generează" was sent with a blank
    model id. The curated list is returned either way."""
    live_ids = None
    try:
        client = get_client(timeout=MODELS_LIST_TIMEOUT_SECONDS).with_options(max_retries=0)
        live = client.models.list()
        live_ids = sorted({m.id for m in live.data})
    except Exception:  # noqa: BLE001 — live list is informational only
        live_ids = None

    return {"models": CURATED_MODELS, "live_available": live_ids}
