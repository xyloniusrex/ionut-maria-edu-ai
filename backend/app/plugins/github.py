"""Plugin: push a saved artifact to a configured GitHub repo.

Wraps the raw Contents-API client in `services/github_push.py` — this
module only adds the plugin manifest (settings schema, applicability) and
the `after_save` hook the harness calls generically for every plugin.
"""

from ..errors import E_PLUGIN_NOT_CONFIGURED, E_PLUGIN_UPSTREAM_ERROR
from ..services import github_push, settings_store
from .base import Plugin, PluginResult, SavedArtifact, SettingsField
from .registry import register

_PLUGIN_ID = "github"


def _settings() -> dict:
    return settings_store.get_plugin_settings(_PLUGIN_ID)


def _is_configured() -> bool:
    s = _settings()
    return bool(s.get("token") and s.get("repo"))


async def _after_save(artifact: SavedArtifact) -> PluginResult:
    s = _settings()
    token = s.get("token")
    repo = s.get("repo")
    branch = s.get("branch") or "main"
    if not token or not repo:
        return PluginResult(
            label="GitHub", ok=False, detail=E_PLUGIN_NOT_CONFIGURED.what, code=E_PLUGIN_NOT_CONFIGURED.code
        )

    try:
        result = await github_push.push_file(
            token,
            repo,
            branch,
            f"materiale/{artifact.path.name}",
            artifact.path.read_bytes(),
            message=f"Adaugă {artifact.path.name}",
        )
    except github_push.GitHubPushError as exc:
        return PluginResult(label="GitHub", ok=False, detail=str(exc), code=E_PLUGIN_UPSTREAM_ERROR.code)

    url = (result.get("content") or {}).get("html_url")
    return PluginResult(label="GitHub", ok=True, url=url)


register(
    Plugin(
        id=_PLUGIN_ID,
        label="GitHub",
        description="Trimite materialul generat direct într-un commit, pe un repo GitHub configurat.",
        accepts=frozenset({"text", "quiz", "presentation", "animation"}),
        settings_schema=[
            SettingsField(key="token", label="Personal access token", kind="password", placeholder="ghp_..."),
            SettingsField(key="repo", label="Repo (owner/nume sau link)", kind="text", placeholder="owner/repo"),
            SettingsField(key="branch", label="Branch", kind="text", placeholder="main"),
        ],
        is_configured=_is_configured,
        after_save=_after_save,
    )
)
