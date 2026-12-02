---
name: add-export-plugin
description: Add a new export/integration plugin (like GitHub push or OneDrive upload) to the IonutMaria educational harness.
---

# Adding an export/integration plugin

A "plugin" is a self-contained post-save hook: it declares which artifact
`kind`s it applies to and a settings schema the generic Settings UI renders
automatically, and exposes a hook the harness calls once a file is saved.
Adding one needs exactly one new file plus (for a backend plugin) one line
of registration — `generate.py`'s generation pipeline never changes.

## First decide: backend plugin or frontend plugin?

- **Backend plugin** (most integrations): the harness itself talks to the
  external service using a server-held secret (an API token, etc.) —
  follow this if the integration needs a token/credential stored in
  Settings. Example: `backend/app/plugins/github.py`.
- **Frontend plugin**: the *browser* talks to the external service
  directly, using a popup-based auth flow (OAuth/MSAL) — no token ever
  touches the backend. Follow this only if that's genuinely how the
  integration authenticates. Example: `frontend/src/plugins/onedrive.tsx`.

Most new integrations (Google Classroom via a service account, a PDF
export service, an email-to-parent service) are backend plugins. The rest
of this file covers that path; skim `onedrive.tsx` directly if you're
doing a frontend one — it's short and the pattern is obvious from reading
it.

## Steps (backend plugin)

1. **Pick an id** — short, lowercase (e.g. `google_classroom`).

2. **Create `backend/app/plugins/<id>.py`**:

```python
"""Plugin: <one-line description — what it sends, where>."""

from ..errors import E_PLUGIN_NOT_CONFIGURED, E_PLUGIN_UPSTREAM_ERROR
from ..services import settings_store
from .base import Plugin, PluginResult, SavedArtifact, SettingsField
from .registry import register

_PLUGIN_ID = "<id>"


def _settings() -> dict:
    return settings_store.get_plugin_settings(_PLUGIN_ID)


def _is_configured() -> bool:
    s = _settings()
    return bool(s.get("<required_field_key>"))  # true once every required field is present


async def _after_save(artifact: SavedArtifact) -> PluginResult:
    s = _settings()
    if not s.get("<required_field_key>"):
        return PluginResult(label="<Display Label>", ok=False, detail=E_PLUGIN_NOT_CONFIGURED.what, code=E_PLUGIN_NOT_CONFIGURED.code)

    try:
        # Do the actual external call here — artifact.path is the saved
        # file on disk, artifact.kind/.skill_id/.topic/.display_path are
        # available if the integration needs them.
        ...
    except Exception as exc:  # replace with the specific exception your client raises
        return PluginResult(label="<Display Label>", ok=False, detail=str(exc), code=E_PLUGIN_UPSTREAM_ERROR.code)

    return PluginResult(label="<Display Label>", ok=True, url="<a link the teacher can open, if any>")


register(
    Plugin(
        id=_PLUGIN_ID,
        label="<Display Label>",
        description="<one Romanian sentence for the Settings panel>",
        accepts=frozenset({"text", "quiz", "presentation", "animation"}),  # narrow this to
                                                                             # just the kinds
                                                                             # that make sense
                                                                             # (e.g. a PDF
                                                                             # exporter might
                                                                             # only accept
                                                                             # {"presentation"})
        settings_schema=[
            SettingsField(key="<required_field_key>", label="<Romanian label>", kind="password", placeholder="..."),
            # kind is "text" | "password" | "textarea" — "password" fields are the only
            # ones the Settings API ever masks (never echoes the raw value back).
        ],
        is_configured=_is_configured,
        after_save=_after_save,
    )
)
```

3. **Register it** in `backend/app/plugins/__init__.py` — add your module
   to the `from . import github` line (alphabetically). Only edit to an
   existing file this process requires.

4. **If the external call is a thin HTTP client**, consider putting the
   raw request logic in its own `backend/app/services/<id>_client.py`
   (mirroring `services/github_push.py`) and having `_after_save` just
   call into it — keeps the plugin module itself about policy
   (configured? what code on failure?) rather than HTTP mechanics.

5. **Verify — registration**:

```bash
docker exec edu-ai-backend python -c "
from app import plugins
p = plugins.get('<id>')
print(p.manifest())
print('configured:', p.is_configured())
"
```

6. **Verify — it shows up live and renders in Settings**:

```bash
curl -s localhost:8000/api/plugins | python3 -m json.tool
curl -s localhost:8000/api/settings | python3 -m json.tool   # your plugin's
                                                                # section appears
                                                                # under "plugins"
```
`SettingsPanel.tsx` renders every plugin's `settings_schema` generically —
no frontend change needed for the fields themselves to appear.

7. **Verify — the real flow** (configure it via `POST /api/settings` with
   `{"plugins": {"<id>": {"<required_field_key>": "..."}}}`, generate
   something whose `kind` is in your `accepts` set, confirm a
   `plugin_result` SSE event comes back `ok: true`; then deliberately
   misconfigure it and confirm `ok: false` with the right `code`).

## Common mistakes

- Forgetting to narrow `accepts` — a plugin that only makes sense for one
  `kind` (e.g. only `presentation`) but declares all four will show its
  button on irrelevant artifacts and likely just fail there.
- Raising an exception from `after_save` instead of returning
  `PluginResult(ok=False, ...)` — both are handled by the harness (an
  uncaught exception becomes a generic `E_UNKNOWN`-coded result), but a
  specific `code` from the taxonomy in `backend/app/errors.py` is far more
  useful to whoever's debugging. Prefer returning the structured result.
- Storing a plugin's settings anywhere other than
  `settings_store.get_plugin_settings(_PLUGIN_ID)` /
  `update_plugin_settings` — that's what keeps `settings_store.py` from
  needing to grow a new field per plugin.
