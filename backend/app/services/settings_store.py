"""Persisted settings store, sectioned by concern.

Backed by a JSON file under /app/data (bind-mounted by docker-compose so it
survives container restarts). Stays a flat file instead of a database —
there's exactly one user per deployment.

Sections:
  - "provider": AI provider config (NVIDIA API key, model idle timeout).
  - "pedagogy": teacher-facing style customization layered on top of the
    (non-negotiable, code-level) safety/pedagogy base prompt — the free-text
    style prompt, plus the default tone/length/detail (see
    `style_options.py`, which owns those keys' valid values).
  - "drawing": how illustrations are produced — whether the drawing
    subagent may write its own matplotlib code ("free drawing") instead of
    only filling one of the fixed templates.
  - "save": where generated files land on the host Desktop.
  - "deck": house style for generated .pptx decks — the look (theme,
    fonts, colors) and the structure (how many slides, how many bullets,
    which standard slides are included). One place to set once, so every
    deck the harness produces comes out looking the same.
  - "text": house style for the prose skills (lecție/poveste) — how many
    sections, how long, whether a recap/reflection question/illustration
    is included. The deck section's counterpart for text.
  - "quiz": house style for quizzes — how many questions, how many
    options each, whether explanations are written, difficulty mix.
  - "agents": the multi-agent pipeline — its master switch and limits,
    plus one namespaced dict per agent role (model/temperature/on-off);
    shape owned by `agents.py` (`AGENT_DEFAULTS` + `get_agent_role`).
  - "subjects": one namespaced dict per subject id, holding that one
    subject's fine-tuning overrides (see `subjects.py`); every key is
    optional and an unset key means "use the code default for this
    subject", never "empty".
  - "memories": the teacher's saved memories (`{"items": [...]}`) and
    their switches — see `memories.py`.
  - "terminal": the debug shell's own preferences (which shell, font
    size, whether to seed history) — see `routers/terminal.py`.
  - "plugins": one namespaced dict per plugin id — shape owned entirely by
    that plugin's own `settings_schema` (see `app/plugins/`), so adding a
    new plugin never requires touching this module.

A settings.json written by the pre-sections version of this app (flat keys
like "nvidia_api_key", "github_token", ...) is migrated into this shape
automatically, once, the first time it's read.
"""

import json
import re
import threading
from pathlib import Path
from typing import Optional

_LOCK = threading.Lock()
_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "settings.json"
_VERSION = 2
_SECTIONS = (
    "provider",
    "pedagogy",
    "save",
    "author",
    "deck",
    "text",
    "quiz",
    "drawing",
    "agents",
    "subjects",
    "memories",
    "terminal",
    "plugins",
)

# legacy flat key -> (section, field) or (section, plugin_id, field)
_LEGACY_KEYS = {
    "nvidia_api_key": ("provider", "nvidia_api_key"),
    "model_timeout_seconds": ("provider", "model_timeout_seconds"),
    "custom_system_prompt": ("pedagogy", "custom_system_prompt"),
    "save_subfolder": ("save", "subfolder"),
    "github_token": ("plugins", "github", "token"),
    "github_repo": ("plugins", "github", "repo"),
    "github_branch": ("plugins", "github", "branch"),
}


def _empty() -> dict:
    return {
        "_version": _VERSION,
        "provider": {},
        "pedagogy": {},
        "save": {},
        "author": {},
        "deck": {},
        "text": {},
        "quiz": {},
        "drawing": {},
        "agents": {},
        "subjects": {},
        "memories": {},
        "terminal": {},
        "plugins": {},
    }


def _migrate_legacy(data: dict) -> dict:
    migrated = _empty()
    for key, dest in _LEGACY_KEYS.items():
        if key not in data or data[key] in (None, ""):
            continue
        value = data[key]
        if len(dest) == 2:
            section, field = dest
            migrated[section][field] = value
        else:
            section, plugin_id, field = dest
            migrated[section].setdefault(plugin_id, {})[field] = value
    return migrated


def _read() -> dict:
    if not _PATH.exists():
        return _empty()
    try:
        data = json.loads(_PATH.read_text())
    except (json.JSONDecodeError, OSError):
        return _empty()
    if data.get("_version") != _VERSION:
        data = _migrate_legacy(data)
        _write(data)
    for section in _SECTIONS:
        data.setdefault(section, {})
    return data


def _write(data: dict) -> None:
    _PATH.parent.mkdir(parents=True, exist_ok=True)
    _PATH.write_text(json.dumps(data, ensure_ascii=False))


def get_section(name: str) -> dict:
    with _LOCK:
        return dict(_read().get(name, {}))


def update_section(name: str, patch: dict) -> dict:
    """Shallow-merges `patch` into section `name`. A field set to "" is how
    callers clear a value (e.g. a cleared API key) — stored as empty rather
    than removed, which is equivalent for every truthiness check this app
    does, and simpler than tracking "clear" as a separate signal."""
    if name == "provider" and "model_timeout_seconds" in patch and patch["model_timeout_seconds"] is not None:
        patch = {**patch, "model_timeout_seconds": _clamp_timeout(patch["model_timeout_seconds"])}
    with _LOCK:
        data = _read()
        section = data.setdefault(name, {})
        section.update(patch)
        _write(data)
        return dict(section)


def get_plugin_settings(plugin_id: str) -> dict:
    with _LOCK:
        return dict(_read().get("plugins", {}).get(plugin_id, {}))


def update_plugin_settings(plugin_id: str, patch: dict) -> dict:
    with _LOCK:
        data = _read()
        plugin_section = data.setdefault("plugins", {}).setdefault(plugin_id, {})
        plugin_section.update(patch)
        _write(data)
        return dict(plugin_section)


# --- convenience wrappers, call-site ergonomics only ---

DEFAULT_MODEL_TIMEOUT_SECONDS = 60
# What this timeout means: how long the model may go *quiet* mid-stream.
# It is not the total generation time, and (since the first-token wait got
# its own, much longer allowance — see
# `routers/generate._first_token_timeout`) it is not the wait for the
# model to start, either.
#
# Timed the default model directly against the live NVIDIA endpoint:
# time-to-first-token ~0.5s, worst inter-chunk gap ~1.6s across several
# content types. But a *reasoning* model is a different shape: it emits
# `reasoning_content` in bursts with real gaps between them, and the
# measured gaps run to tens of seconds.
#
# The floor was 20s, which this app's own error message already called
# too low ("minim recomandat: 60s"). That is a trap, not a floor: the
# settings page let a teacher pick a number at which generation
# reliably fails, and the failure then blamed NVIDIA. 45s is below the
# recommendation but above every measured gap, so it is a floor in the
# sense of "no value here can make a working model look broken".
MIN_MODEL_TIMEOUT_SECONDS = 45


def _clamp_timeout(value) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return DEFAULT_MODEL_TIMEOUT_SECONDS
    return max(parsed, MIN_MODEL_TIMEOUT_SECONDS)


def get_api_key() -> Optional[str]:
    return get_section("provider").get("nvidia_api_key") or None


def has_api_key() -> bool:
    return bool(get_api_key())


def get_custom_system_prompt() -> Optional[str]:
    return get_section("pedagogy").get("custom_system_prompt") or None


def get_save_subfolder() -> str:
    return get_section("save").get("subfolder") or ""


def get_model_timeout_seconds() -> int:
    """Idle timeout: if the model goes this long without sending any new
    token (content or reasoning), the generation is aborted. Clamped to
    MIN_MODEL_TIMEOUT_SECONDS on read too, so a value stored before the
    floor existed (or written directly to the JSON file) self-heals
    without needing a manual re-save."""
    value = get_section("provider").get("model_timeout_seconds")
    if value is None:
        return DEFAULT_MODEL_TIMEOUT_SECONDS
    return _clamp_timeout(value)


# --- deck ("house style") section ---------------------------------------

# The single source of truth for what a generated .pptx looks like when the
# teacher hasn't changed anything. Every key here is also the complete list
# of keys the API accepts for the "deck" section, and each value's type is
# what a stored value is coerced to on read — so a hand-edited settings.json
# (or a value written by an older build) can never crash a generation, it
# just falls back to the default for that one field.
#
# "theme": "auto" keeps the existing per-subject keyword matching
# (pptx_theme.pick_theme); any motif id from pptx_theme.THEMES pins every
# deck to that one palette instead, which is what "make them all look the
# same" means for a school that wants one identity.
DECK_DEFAULTS = {
    "theme": "auto",
    "font": "Calibri",
    "primary_color": "",  # "" = use the theme's own primary
    "accent_color": "",  # "" = use the theme's own accent
    "slides_min": 5,
    "slides_max": 7,
    "bullets_min": 4,
    "bullets_max": 5,
    "body_font_size": 20,
    "include_notes": True,
    "include_diagrams": True,
    "include_closing_slide": True,
    "show_slide_numbers": True,
}

_DECK_INT_BOUNDS = {
    "slides_min": (1, 30),
    "slides_max": (1, 30),
    "bullets_min": (1, 10),
    "bullets_max": (1, 10),
    "body_font_size": (10, 40),
}

_HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def _coerce_bool(value, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "da"):
            return True
        if lowered in ("false", "0", "no", "nu"):
            return False
    return default


def _coerce_int(value, default: int, bounds) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    low, high = bounds
    return max(low, min(high, parsed))


def _coerce_color(value) -> str:
    """A color override is either a valid #rgb/#rrggbb string or absent.
    Anything else is dropped rather than rejected — a half-typed color in
    the settings file must not break every deck that follows."""
    if not isinstance(value, str):
        return ""
    candidate = value.strip()
    if not candidate:
        return ""
    if not candidate.startswith("#"):
        candidate = "#" + candidate
    return candidate.upper() if _HEX_COLOR.match(candidate) else ""


def _coerce_deck(stored: dict) -> dict:
    deck = dict(DECK_DEFAULTS)
    for key, default in DECK_DEFAULTS.items():
        if key not in stored:
            continue
        value = stored[key]
        if isinstance(default, bool):
            deck[key] = _coerce_bool(value, default)
        elif key in _DECK_INT_BOUNDS:
            deck[key] = _coerce_int(value, default, _DECK_INT_BOUNDS[key])
        elif key.endswith("_color"):
            deck[key] = _coerce_color(value)
        elif isinstance(value, str) and value.strip():
            deck[key] = value.strip()
    # A reversed range would make the prompt ask for "7-5 slide-uri".
    if deck["slides_max"] < deck["slides_min"]:
        deck["slides_max"] = deck["slides_min"]
    if deck["bullets_max"] < deck["bullets_min"]:
        deck["bullets_max"] = deck["bullets_min"]
    return deck


def get_deck_settings() -> dict:
    """The deck house style, every key present and every value already
    coerced/clamped — callers (`pptx_builder`, `pptx_theme`, the
    `prezentare` prompt) can read fields directly with no `.get` defaults
    of their own."""
    return _coerce_deck(get_section("deck"))


# --- drawing section ----------------------------------------------------

# "free_drawing": let the drawing subagent write its own matplotlib code
# for things no fixed template covers (see `free_drawing.py`), instead of
# only filling one of `diagram_templates.py`'s specs. Model-authored code,
# run in the same sandbox as the `animatie` skill's — opt-outable because
# that is a materially different trust level from a filled-in template.
DRAWING_DEFAULTS = {
    "free_drawing": True,
}


def get_drawing_settings() -> dict:
    stored = get_section("drawing")
    return {
        key: _coerce_bool(stored[key], default) if key in stored else default
        for key, default in DRAWING_DEFAULTS.items()
    }


def free_drawing_enabled() -> bool:
    return get_drawing_settings()["free_drawing"]


def coerce_deck(stored: dict) -> dict:
    """`get_deck_settings`' coercion, exposed for callers that build a deck
    dict themselves and need it validated the same way — notably
    `subjects.effective_deck`, which layers a subject's overrides on top of
    the saved values and must not be able to produce an out-of-bounds or
    reversed range."""
    return _coerce_deck(stored)


# --- provider: the default model --------------------------------------

def get_default_model() -> str:
    """The model id the picker starts on. Empty means "the catalog's own
    default" — resolved by `fallback_model()` rather than here, so this
    stays a pure settings read."""
    return get_section("provider").get("default_model") or ""


def fallback_model() -> str:
    """The model to use when nothing else specified one: the teacher's
    saved default, else the catalog default. Imported lazily because
    `catalog` is a leaf module and this one is imported by almost
    everything — keeping the dependency inside the function keeps the
    import graph acyclic no matter what catalog grows into."""
    from .catalog import DEFAULT_MODEL_ID

    return get_default_model() or DEFAULT_MODEL_ID


# --- agents section -----------------------------------------------------

# The multi-agent pipeline's own limits. Every number here is a trade-off
# between quality and the two things that actually bite: NVIDIA's
# unpublished per-minute rate limit (~40 req/min on the free tier, see
# `catalog.py`), and how long a teacher will watch a progress bar.
#
#   - "pipeline": master switch. Off, every skill makes exactly one model
#     call, which is what this app did before agents existed.
#   - "max_parallel": how many subagent calls run at once. A 7-slide deck
#     with text+note+diagram+review per slide is ~28 calls; at 3 in
#     flight that stays comfortably under the rate limit while still
#     finishing in well under two minutes.
#   - "retries": extra attempts per subagent call (so 1 = two tries).
#     A failed subagent degrades one slide, not the deck, so this is
#     deliberately small.
#   - "call_timeout_seconds": whole-request deadline for one subagent
#     call. Unlike the streamed main call (which has an *idle* timeout),
#     these are short bounded calls — one that hasn't answered in a
#     minute and a half is stuck, not slow.
#   - "post_process_timeout_seconds": how long everything after the
#     streamed plan (all the agents, the sandboxed renders, the .pptx
#     assembly) may report *nothing* before it counts as stalled. Time
#     since the last agent step, not total time: it was a total, and a
#     deck whose thirty steps were all succeeding visibly, one after
#     another, got killed the moment their sum crossed the budget —
#     failing at the end, after every agent has already run, is the most
#     expensive way to fail, and "slow" was never the thing worth
#     aborting. Measured: a five-slide science deck with three diagrams
#     and two fallback-model rescues took 235s in total, while its
#     longest single silence was one subagent call. See
#     `routers/generate._stall_budget`, which also floors this at one
#     call deadline plus a margin so the two settings cannot contradict
#     each other.
#   - "skills_off": skill ids that keep the single-call path even while
#     the pipeline is on.
#   - "fallback_model": after the configured retries, try one last time
#     on the model measured most reliable for bounded calls
#     (`agents.STRUCTURED`) instead of giving up. Measured need, not
#     speculation: with the catalog default picked for the main model,
#     every one of five per-section writer calls returned an empty
#     response twice in a row — the reasoning spiral documented in
#     `catalog.py` — while the same prompts on Nemotron 3 Ultra answer in
#     seconds. Retrying the same model again cannot fix that; changing
#     model can.
AGENT_DEFAULTS = {
    "pipeline": True,
    "max_parallel": 3,
    "retries": 1,
    "fallback_model": True,
    "call_timeout_seconds": 90,
    # A stall threshold now, not a total — 480s of *complete silence* was
    # never the intent, and waiting eight minutes to report a wedged
    # pipeline is its own kind of broken.
    "post_process_timeout_seconds": 240,
    "skills_off": [],
}

_AGENT_INT_BOUNDS = {
    "max_parallel": (1, 8),
    "retries": (0, 3),
    "call_timeout_seconds": (20, 300),
    "post_process_timeout_seconds": (60, 900),
}


def get_agent_settings() -> dict:
    """The pipeline's limits, every key present and clamped."""
    stored = get_section("agents")
    result = dict(AGENT_DEFAULTS)
    for key, default in AGENT_DEFAULTS.items():
        if key not in stored:
            continue
        value = stored[key]
        if isinstance(default, bool):
            result[key] = _coerce_bool(value, default)
        elif key in _AGENT_INT_BOUNDS:
            result[key] = _coerce_int(value, default, _AGENT_INT_BOUNDS[key])
        elif isinstance(default, list):
            result[key] = [str(v) for v in value if str(v).strip()] if isinstance(value, list) else []
    return result


def update_agent_settings(patch: dict) -> dict:
    allowed = {k: v for k, v in patch.items() if k in AGENT_DEFAULTS}
    if allowed:
        update_section("agents", allowed)
    return get_agent_settings()


def get_agent_role(role_id: str) -> dict:
    """One agent role's stored overrides — only the keys the teacher has
    actually changed. `agents.resolve` layers these over the role's code
    defaults, so an empty dict here means "all defaults"."""
    roles = get_section("agents").get("roles")
    stored = roles.get(role_id) if isinstance(roles, dict) else None
    return dict(stored) if isinstance(stored, dict) else {}


_ROLE_KEYS = ("enabled", "model", "temperature", "max_tokens")


def update_agent_role(role_id: str, patch: dict) -> dict:
    """Shallow-merges one role's overrides. A key set to "" (model) or
    removed by the UI's "reset" means "fall back to the code default",
    which is why resolve() treats blank as unset rather than invalid."""
    clean = {}
    for key in _ROLE_KEYS:
        if key not in patch:
            continue
        value = patch[key]
        if key == "enabled":
            clean[key] = bool(value)
        elif key == "model":
            clean[key] = str(value or "").strip()
        elif key == "temperature":
            try:
                clean[key] = max(0.0, min(2.0, float(value)))
            except (TypeError, ValueError):
                continue
        else:
            try:
                clean[key] = max(128, min(16384, int(value)))
            except (TypeError, ValueError):
                continue
    if not clean:
        return get_agent_role(role_id)
    with _LOCK:
        data = _read()
        section = data.setdefault("agents", {})
        roles = section.setdefault("roles", {})
        if not isinstance(roles, dict):
            roles = section["roles"] = {}
        roles.setdefault(role_id, {}).update(clean)
        _write(data)
        return dict(roles[role_id])


def reset_agent_role(role_id: str) -> dict:
    with _LOCK:
        data = _read()
        roles = data.setdefault("agents", {}).setdefault("roles", {})
        if isinstance(roles, dict):
            roles.pop(role_id, None)
        _write(data)
    return {}


# --- subjects section ---------------------------------------------------

# The complete set of per-subject override keys, and what an *unset* key
# means. Every one of them is "inherit" when left at this value, so a
# teacher who tunes one subject changes nothing about the other eleven:
#   - "" for text/select fields and for `model`/`theme`/`tone`/...
#   - [] for the two list fields (visual templates, slide arc)
#   - 0 for the four count overrides (inherit the deck house style)
# `subjects.resolve` is the only reader; it validates every value against
# the vocabularies it owns, so a hand-edited settings.json degrades to
# "override ignored" rather than to a failed generation.
SUBJECT_OVERRIDE_DEFAULTS = {
    "enabled": True,
    "label": "",
    "extra_prompt": "",
    "rules_extra": "",
    "vocabulary_extra": "",
    "avoid_extra": "",
    "visual_templates": [],
    "slide_arc": [],
    "theme": "",
    "model": "",
    "tone": "",
    "length": "",
    "detail": "",
    "slides_min": 0,
    "slides_max": 0,
    "bullets_min": 0,
    "bullets_max": 0,
}

_SUBJECT_INT_BOUNDS = {
    "slides_min": (0, 30),
    "slides_max": (0, 30),
    "bullets_min": (0, 10),
    "bullets_max": (0, 10),
}


def get_subject_overrides(subject_id: str) -> dict:
    """One subject's overrides, every key present and coerced."""
    stored_all = get_section("subjects")
    stored = stored_all.get(subject_id) if isinstance(stored_all, dict) else None
    stored = stored if isinstance(stored, dict) else {}
    result = dict(SUBJECT_OVERRIDE_DEFAULTS)
    for key, default in SUBJECT_OVERRIDE_DEFAULTS.items():
        if key not in stored:
            continue
        value = stored[key]
        if isinstance(default, bool):
            result[key] = _coerce_bool(value, default)
        elif key in _SUBJECT_INT_BOUNDS:
            result[key] = _coerce_int(value, default, _SUBJECT_INT_BOUNDS[key])
        elif isinstance(default, list):
            result[key] = [str(v).strip() for v in value if str(v).strip()] if isinstance(value, list) else []
        else:
            result[key] = str(value or "")
    return result


def update_subject_overrides(subject_id: str, patch: dict) -> dict:
    clean = {k: v for k, v in patch.items() if k in SUBJECT_OVERRIDE_DEFAULTS}
    if clean:
        with _LOCK:
            data = _read()
            section = data.setdefault("subjects", {})
            if not isinstance(section, dict):
                section = data["subjects"] = {}
            section.setdefault(subject_id, {}).update(clean)
            _write(data)
    return get_subject_overrides(subject_id)


def reset_subject_overrides(subject_id: str) -> dict:
    with _LOCK:
        data = _read()
        section = data.setdefault("subjects", {})
        if isinstance(section, dict):
            section.pop(subject_id, None)
        _write(data)
    return get_subject_overrides(subject_id)


# --- terminal section ---------------------------------------------------

# "shell": "auto" prefers fish when the image has it (for its
# autosuggestions and tab completion — see routers/terminal.py) and falls
# back to bash; the explicit values pin one.
TERMINAL_DEFAULTS = {
    "shell": "auto",
    "font_size": 13,
    "seed_history": True,
    "show_memories": True,
}

_TERMINAL_SHELLS = ("auto", "fish", "bash")


def get_terminal_settings() -> dict:
    stored = get_section("terminal")
    result = dict(TERMINAL_DEFAULTS)
    for key, default in TERMINAL_DEFAULTS.items():
        if key not in stored:
            continue
        value = stored[key]
        if isinstance(default, bool):
            result[key] = _coerce_bool(value, default)
        elif key == "font_size":
            result[key] = _coerce_int(value, default, (9, 24))
        elif key == "shell":
            result[key] = value if value in _TERMINAL_SHELLS else default
    return result


def update_terminal_settings(patch: dict) -> dict:
    allowed = {k: v for k, v in patch.items() if k in TERMINAL_DEFAULTS}
    if allowed:
        update_section("terminal", allowed)
    return get_terminal_settings()


# --- author section: who signs the material ---------------------------

# The teacher's own name, stamped on what the harness produces. Not part
# of `deck` on purpose — see services/signature.py for why, and for the
# formatting every caller shares.
#
# Both switches default to True while `name` defaults to "": an empty name
# signs nothing at all (`signature.lines()` returns []), so a fresh
# install behaves exactly as it did before this section existed, and
# filling in the name is the only step needed to turn it on.
AUTHOR_DEFAULTS = {
    "name": "",
    "title": "",  # "Prof. înv. primar", "Educatoare", ...
    "school": "",
    "prefix": "Material realizat de",
    "sign_decks": True,
    "sign_texts": True,
}

# Long enough for "Prof. înv. primar" plus a double-barrelled name and a
# full school name; short enough that none of them can push the cover
# slide's signature line onto a second row.
_AUTHOR_MAX_LEN = 120


def _coerce_author_text(value, default: str) -> str:
    """One signature field. Newlines are collapsed rather than rejected:
    the three fields are each rendered as part of a single line, and a
    pasted name with a stray newline in it should sign correctly, not
    break the layout."""
    if not isinstance(value, str):
        return default
    return " ".join(value.split())[:_AUTHOR_MAX_LEN]


def get_author_settings() -> dict:
    stored = get_section("author")
    result = dict(AUTHOR_DEFAULTS)
    for key, default in AUTHOR_DEFAULTS.items():
        if key not in stored:
            continue
        value = stored[key]
        if isinstance(default, bool):
            result[key] = _coerce_bool(value, default)
        else:
            result[key] = _coerce_author_text(value, default)
    return result


def update_author_settings(patch: dict) -> dict:
    allowed = {k: v for k, v in patch.items() if k in AUTHOR_DEFAULTS}
    if allowed:
        update_section("author", allowed)
    return get_author_settings()


# --- text section: the house style for lecție/poveste ------------------

# `deck` does this job for presentations; nothing did it for the two prose
# skills, whose length and structure were hardcoded in their prompt
# strings ("150-250 de cuvinte", "Să ținem minte:", one reflection
# question). Those are exactly the things a teacher wants different for a
# recap sheet and for a full lesson, so they live here now, read by the
# text pipeline's planner and by each section writer.
TEXT_DEFAULTS = {
    "sections_min": 3,
    "sections_max": 5,
    "words_min": 150,
    "words_max": 300,
    "include_recap": True,
    "include_question": True,
    "include_illustration": True,
}

_TEXT_INT_BOUNDS = {
    "sections_min": (1, 10),
    "sections_max": (1, 10),
    "words_min": (50, 2000),
    "words_max": (50, 2000),
}


def get_text_settings() -> dict:
    stored = get_section("text")
    result = dict(TEXT_DEFAULTS)
    for key, default in TEXT_DEFAULTS.items():
        if key not in stored:
            continue
        value = stored[key]
        if isinstance(default, bool):
            result[key] = _coerce_bool(value, default)
        elif key in _TEXT_INT_BOUNDS:
            result[key] = _coerce_int(value, default, _TEXT_INT_BOUNDS[key])
    if result["sections_max"] < result["sections_min"]:
        result["sections_max"] = result["sections_min"]
    if result["words_max"] < result["words_min"]:
        result["words_max"] = result["words_min"]
    return result


def update_text_settings(patch: dict) -> dict:
    allowed = {k: v for k, v in patch.items() if k in TEXT_DEFAULTS}
    if allowed:
        update_section("text", allowed)
    return get_text_settings()


# --- quiz section -------------------------------------------------------

# "difficulty" is a mix, not a level: a quiz where every question is hard
# tells a teacher nothing about who understood the basics, and one where
# every question is easy tells them nothing at all.
QUIZ_DEFAULTS = {
    "questions": 5,
    "options": 3,
    "include_explanations": True,
    "difficulty": "mixt",
}

_QUIZ_INT_BOUNDS = {"questions": (2, 20), "options": (2, 5)}
QUIZ_DIFFICULTIES = ("usor", "mixt", "greu")


def get_quiz_settings() -> dict:
    stored = get_section("quiz")
    result = dict(QUIZ_DEFAULTS)
    for key, default in QUIZ_DEFAULTS.items():
        if key not in stored:
            continue
        value = stored[key]
        if isinstance(default, bool):
            result[key] = _coerce_bool(value, default)
        elif key in _QUIZ_INT_BOUNDS:
            result[key] = _coerce_int(value, default, _QUIZ_INT_BOUNDS[key])
        elif key == "difficulty":
            result[key] = value if value in QUIZ_DIFFICULTIES else default
    return result


def update_quiz_settings(patch: dict) -> dict:
    allowed = {k: v for k, v in patch.items() if k in QUIZ_DEFAULTS}
    if allowed:
        update_section("quiz", allowed)
    return get_quiz_settings()
