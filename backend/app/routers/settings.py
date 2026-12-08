"""The settings API: one snapshot out, one patch in.

`GET /api/settings` returns everything the settings page renders —
including each section's *defaults* and its *choice lists*, so the UI
never hardcodes a bound, an option list or a factory value, and a "revert
to defaults" button is just a POST of what the server already sent.

`POST /api/settings` takes a partial patch, one key per section. Sections
differ in how closed their shape is, and that difference is deliberate:

  - `deck`, `text`, `quiz`, `drawing`, `terminal`, `agents.pipeline` are
    closed typed shapes (a DEFAULTS dict in `settings_store`), so unknown
    keys are dropped rather than stored;
  - `plugins` and `agents.roles` are namespaced per id, with the shape
    owned by the plugin / the agent role;
  - `subjects` is namespaced per subject id, validated against
    `settings_store.SUBJECT_OVERRIDE_DEFAULTS`.

Saved memories are the one thing not here — every operation on them is a
list operation on one record, which doesn't fit a shallow merge. See
`routers/memories.py`.
"""

from typing import Dict, Optional

from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel

from .. import plugins, skills
from ..services import agents, memories, model_finder, pptx_theme, settings_store, shell_profile
from ..services import signature, style_options, subjects

router = APIRouter()


class AgentsUpdate(BaseModel):
    # The pipeline's own limits (see settings_store.AGENT_DEFAULTS).
    pipeline: Optional[dict] = None
    # {role_id: {enabled?, model?, temperature?, max_tokens?}}
    roles: Optional[Dict[str, dict]] = None


class SettingsUpdate(BaseModel):
    provider: Optional[dict] = None
    pedagogy: Optional[dict] = None
    save: Optional[dict] = None
    author: Optional[dict] = None
    deck: Optional[dict] = None
    text: Optional[dict] = None
    quiz: Optional[dict] = None
    drawing: Optional[dict] = None
    agents: Optional[AgentsUpdate] = None
    # {subject_id: {<override keys>}}
    subjects: Optional[Dict[str, dict]] = None
    terminal: Optional[dict] = None
    plugins: Optional[Dict[str, dict]] = None


class ResetRequest(BaseModel):
    """Clears stored overrides so the code defaults apply again.

    `target` names what to clear: "subject" or "agent_role" (both need
    `id`), or one of the closed sections ("deck", "text", "quiz",
    "agents", "drawing", "terminal", "author"). Needed because for the namespaced
    sections "default" is the *absence* of a stored value, which a patch
    of values cannot express."""

    target: str
    id: Optional[str] = None


def _masked_plugin_values(plugin) -> dict:
    """Mirrors every declared field, but a "password" field never echoes
    its raw value back — only whether one is stored."""
    stored = settings_store.get_plugin_settings(plugin.id)
    values: dict = {}
    for field in plugin.settings_schema:
        value = stored.get(field.key)
        if field.kind == "password":
            values[field.key] = {"has_value": bool(value)}
        else:
            values[field.key] = value or ""
    return values


def _snapshot() -> dict:
    provider = settings_store.get_section("provider")
    terminal = settings_store.get_terminal_settings()
    return {
        "provider": {
            "has_api_key": bool(provider.get("nvidia_api_key")),
            "default_model": settings_store.get_default_model(),
        },
        "pedagogy": {
            "custom_system_prompt": settings_store.get_custom_system_prompt() or "",
            # The default tone/length/detail the sidebar preselects, keyed
            # "default_<group>" — validated against style_options, so a
            # value no longer offered reads back as that group's default.
            **{f"default_{k}": v for k, v in style_options.stored_defaults().items()},
        },
        "style_groups": [g.manifest() for g in style_options.GROUPS],
        "drawing": settings_store.get_drawing_settings(),
        "save": {"subfolder": settings_store.get_save_subfolder()},
        # Who signs the material, plus the signature exactly as it will be
        # rendered — so the UI shows the result instead of asking the
        # teacher to picture how three fields get joined into two lines.
        "author": settings_store.get_author_settings(),
        "author_defaults": settings_store.AUTHOR_DEFAULTS,
        "author_preview": signature.lines(),
        # Echoed already-coerced, plus the picker's options and the
        # factory defaults — so the UI never has to hardcode either and a
        # "Reset" button is just a POST of `deck_defaults`.
        "deck": settings_store.get_deck_settings(),
        "deck_defaults": settings_store.DECK_DEFAULTS,
        "deck_theme_choices": pptx_theme.theme_choices(),
        # The deck section's counterparts for the other skill families.
        "text": settings_store.get_text_settings(),
        "text_defaults": settings_store.TEXT_DEFAULTS,
        "quiz": settings_store.get_quiz_settings(),
        "quiz_defaults": settings_store.QUIZ_DEFAULTS,
        "quiz_difficulties": list(settings_store.QUIZ_DIFFICULTIES),
        # The agent roles, their stored overrides and the pipeline limits.
        "agents": agents.manifest(),
        # Every subject profile plus its overrides, and the vocabularies
        # (visual templates, slide roles) those overrides pick from.
        "subjects": subjects.manifest(),
        # Memories themselves live behind /api/memories; this is just
        # their switches and counts, so the settings page can show them
        # without a second request.
        "memories": {"settings": memories.settings(), "stats": memories.stats()},
        "terminal": {
            "settings": terminal,
            "defaults": settings_store.TERMINAL_DEFAULTS,
            **shell_profile.info(terminal["shell"]),
        },
        # Which content types exist, for the per-memory and per-agent
        # scoping pickers.
        "skills": [s.manifest() for s in skills.all()],
        "plugins": {
            p.id: {**p.manifest(), "values": _masked_plugin_values(p)} for p in plugins.all()
        },
    }


@router.get("/api/settings")
def read_settings():
    return _snapshot()


async def _probe_new_key() -> None:
    """Runs on the event loop after the response (an async background
    task), which `model_finder.start` needs to schedule its probe."""
    model_finder.start()


@router.post("/api/settings")
def write_settings(body: SettingsUpdate, background: BackgroundTasks):
    if body.provider:
        settings_store.update_section("provider", body.provider)
        # A new key can see different models: its old measurements no
        # longer apply (results are tied to the key), so measure again.
        if body.provider.get("nvidia_api_key"):
            background.add_task(_probe_new_key)
    if body.pedagogy:
        patch = {
            key: style_options.coerce_default(key, value) if style_options.is_default_key(key) else value
            for key, value in body.pedagogy.items()
        }
        settings_store.update_section("pedagogy", patch)
    if body.save:
        settings_store.update_section("save", body.save)
    if body.author:
        settings_store.update_author_settings(body.author)
    if body.deck:
        # Unknown keys are dropped rather than stored: the deck section is
        # a closed, typed shape (DECK_DEFAULTS), unlike the plugin
        # sections whose shape each plugin owns.
        patch = {k: v for k, v in body.deck.items() if k in settings_store.DECK_DEFAULTS}
        if patch:
            settings_store.update_section("deck", patch)
    if body.text:
        settings_store.update_text_settings(body.text)
    if body.quiz:
        settings_store.update_quiz_settings(body.quiz)
    if body.drawing:
        patch = {k: bool(v) for k, v in body.drawing.items() if k in settings_store.DRAWING_DEFAULTS}
        if patch:
            settings_store.update_section("drawing", patch)
    if body.agents:
        if body.agents.pipeline:
            settings_store.update_agent_settings(body.agents.pipeline)
        for role_id, patch in (body.agents.roles or {}).items():
            # Silently ignores an unknown role id rather than 400-ing: a
            # stale page sending a role that was renamed should not block
            # the rest of the patch it sent with it.
            if role_id in {r.id for r in agents.ROLES}:
                settings_store.update_agent_role(role_id, patch)
    if body.subjects:
        known = {p.id for p in subjects.PROFILES}
        for subject_id, patch in body.subjects.items():
            if subject_id in known:
                settings_store.update_subject_overrides(subject_id, patch)
    if body.terminal:
        settings_store.update_terminal_settings(body.terminal)
    if body.plugins:
        for plugin_id, patch in body.plugins.items():
            settings_store.update_plugin_settings(plugin_id, patch)
    return _snapshot()


@router.post("/api/settings/reset")
def reset_settings(body: ResetRequest):
    target = body.target
    if target == "subject" and body.id:
        settings_store.reset_subject_overrides(body.id)
    elif target == "agent_role" and body.id:
        settings_store.reset_agent_role(body.id)
    elif target == "deck":
        settings_store.update_section("deck", dict(settings_store.DECK_DEFAULTS))
    elif target == "text":
        settings_store.update_section("text", dict(settings_store.TEXT_DEFAULTS))
    elif target == "quiz":
        settings_store.update_section("quiz", dict(settings_store.QUIZ_DEFAULTS))
    elif target == "agents":
        settings_store.update_section("agents", {**settings_store.AGENT_DEFAULTS, "roles": {}})
    elif target == "drawing":
        settings_store.update_section("drawing", dict(settings_store.DRAWING_DEFAULTS))
    elif target == "terminal":
        settings_store.update_section("terminal", dict(settings_store.TERMINAL_DEFAULTS))
    elif target == "author":
        settings_store.update_section("author", dict(settings_store.AUTHOR_DEFAULTS))
    return _snapshot()
