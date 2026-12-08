from fastapi import APIRouter, HTTPException

from ..errors import E_AUTH_MISSING, HarnessError
from ..nvidia_client import MODELS_LIST_TIMEOUT_SECONDS, get_client
from ..services import model_finder, settings_store
from ..services.catalog import CURATED_MODELS, default_model_id

router = APIRouter()

# Picker order, which is also what the sidebar falls back to when there is
# no default: vetted models the finder says work (in the catalog's own,
# human-judged order), then working models it discovered (fastest first),
# then unmeasured ones, then everything that failed — a failing model
# must never lead the list.
_CURATED_INDEX = {m["id"]: i for i, m in enumerate(CURATED_MODELS)}


def _pretty(model_id: str) -> str:
    name = model_id.split("/", 1)[-1].replace("-", " ")
    return f"{name} — găsit automat"


def _merged_models() -> list:
    """The curated catalog with each entry's flags replaced by what the
    finder measured on this key, plus every model the finder found
    working that the catalog does not list."""
    probe = model_finder.results() or {}
    measured = probe.get("models") or {}
    out = []
    for model in CURATED_MODELS:
        entry = dict(model)
        m = measured.get(model["id"])
        if m is not None:
            m = {**m, "verdict_label": model_finder.VERDICTS.get(m.get("verdict"), m.get("verdict"))}
            entry.update(
                responsive=bool(m.get("responsive")) and m.get("verdict") not in ("unavailable", "not_chat"),
                supports_tools=bool(m.get("supports_tools")),
                probe=m,
            )
        out.append(entry)
    known = {m["id"] for m in CURATED_MODELS}
    for model_id, m in measured.items():
        m = {**m, "verdict_label": model_finder.VERDICTS.get(m.get("verdict"), m.get("verdict"))}
        if model_id not in known and m.get("verdict") in ("works", "flaky"):
            out.append(
                {
                    "id": model_id,
                    "label": _pretty(model_id),
                    # Pedagogical fit is a human judgement — never inferred
                    # from a probe (see catalog.py).
                    "good_for": [],
                    "supports_tools": bool(m.get("supports_tools")),
                    "responsive": True,
                    "discovered": True,
                    "probe": m,
                }
            )

    def rank(entry: dict) -> tuple:
        probe = entry.get("probe") or {}
        verdict = probe.get("verdict")
        curated = entry["id"] in _CURATED_INDEX
        if entry.get("responsive") is False:
            group = 5
        elif verdict == "works":
            group = 0 if curated else 1
        elif verdict is None:
            group = 2
        else:
            group = 3 if verdict in ("flaky", "busy") else 4
        order = _CURATED_INDEX[entry["id"]] if curated and group != 1 else 100 + (probe.get("task_seconds") or 1e9)
        return (group, order)

    return sorted(out, key=rank)


def _probe_summary() -> dict:
    data = model_finder.results()
    return {
        **model_finder.progress(),
        "probed_at": (data or {}).get("finished_at"),
        "stale": model_finder.is_stale(),
        "recommended": (data or {}).get("recommended") or {"default": "", "fallback": ""},
    }


@router.get("/api/models")
def list_models():
    """The models the picker offers, measured where possible, plus what
    this account's key can see right now.

    The live lookup is strictly best-effort and on a short leash: it used
    to run on the SDK's default 600-second timeout with two retries, so a
    quiet NVIDIA endpoint could leave the model picker empty for many
    minutes with no error — and an empty picker meant the sidebar had no
    model selected at all, so the next "Generează" was sent with a blank
    model id. The model list is returned either way.

    `default` is the model the sidebar should start on: the teacher's
    saved default, else the finder's pick, else the catalog's. Before it
    existed the sidebar ignored the saved default and took whatever came
    first in the list."""
    live_ids = None
    try:
        client = get_client(timeout=MODELS_LIST_TIMEOUT_SECONDS).with_options(max_retries=0)
        live = client.models.list()
        live_ids = sorted({m.id for m in live.data})
    except Exception:  # noqa: BLE001 — live list is informational only
        live_ids = None

    return {
        "models": _merged_models(),
        "live_available": live_ids,
        "default": settings_store.get_default_model() or default_model_id(),
        "probe": _probe_summary(),
    }


@router.get("/api/models/probe")
def probe_status():
    """The finder's progress and its last full result, every model's
    measurements included — what the settings page's table renders."""
    data = model_finder.results() or {}
    return {**_probe_summary(), "models": data.get("models") or {}, "verdicts": model_finder.VERDICTS}


@router.post("/api/models/probe")
async def probe_start():
    """Starts a fresh probe in the background (or joins the running one)
    and returns at once; the page polls GET for progress."""
    if not (settings_store.get_api_key() or model_finder.settings.nvidia_api_key):
        raise HTTPException(status_code=400, detail=HarnessError(E_AUTH_MISSING).to_dict())
    model_finder.start(force=True)
    return probe_status()
