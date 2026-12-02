from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import plugins
from ..errors import E_PLUGIN_NOT_CONFIGURED, E_UNKNOWN, HarnessError, get_spec
from ..services import storage

router = APIRouter()


def _harness_error(exc: Exception) -> HarnessError:
    if isinstance(exc, HarnessError):
        return exc
    return HarnessError(E_UNKNOWN, detail=str(exc))


@router.get("/api/plugins")
def list_plugins():
    return {"plugins": [p.manifest() for p in plugins.all()]}


class PluginRunRequest(BaseModel):
    path: str


@router.post("/api/plugins/{plugin_id}/run")
async def run_plugin(plugin_id: str, req: PluginRunRequest):
    try:
        plugin = plugins.get(plugin_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=_harness_error(exc).to_dict()) from exc

    if not plugin.is_configured():
        raise HTTPException(status_code=400, detail=HarnessError(E_PLUGIN_NOT_CONFIGURED).to_dict())

    try:
        path = storage.ensure_within_root(Path(req.path))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Fișierul nu a fost găsit.")

    # Best-effort: recover which skill produced this file from its name
    # (see storage.save_file's naming convention) so the plugin has
    # something to report against — not required for the push itself.
    skill_id = storage.skill_id_from_filename(path.name) or ""

    artifact = plugins.SavedArtifact(
        path=path, skill_id=skill_id, kind="", topic="", display_path=storage.display_path(path)
    )

    try:
        result = await plugin.after_save(artifact)
    except Exception as exc:  # noqa: BLE001 — surfaced to the UI as a structured error
        raise HTTPException(status_code=502, detail=_harness_error(exc).to_dict()) from exc

    if result is None:
        raise HTTPException(
            status_code=502,
            detail=HarnessError(E_UNKNOWN, detail=f"„{plugin.label}” nu a returnat un rezultat.").to_dict(),
        )
    if not result.ok:
        spec = get_spec(result.code) if result.code else E_UNKNOWN
        raise HTTPException(status_code=502, detail=HarnessError(spec, detail=result.detail).to_dict())

    return {"label": result.label, "ok": result.ok, "url": result.url, "detail": result.detail, "code": result.code}
