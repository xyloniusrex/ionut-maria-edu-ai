"""Curated catalog of NVIDIA-hosted models that work well for this app.

The IDs match NVIDIA's OpenAI-compatible endpoint (integrate.api.nvidia.com).
Users can pick any of these from the UI; the backend will also try to merge
in whatever the account actually has access to at /v1/models.

Free-tier reality as of this writing (verified via NVIDIA's developer
forum, not assumed): build.nvidia.com is no longer credit-based — it's
unpublished per-model rate limits (commonly ~40 req/min, ~10k req/day,
shown in the account UI, not documented per model). No signup payment
method is required.

Two independent flags, both set from empirical probes against THIS
account's key, never from NVIDIA's model-card claims:

  - `responsive`: the model answers at all. A model that goes dark here
    does NOT return a clean 4xx — it keeps the connection open and sends
    nothing. Since there is no generation timeout any more (see
    `nvidia_client.NO_TIMEOUT`), picking one of these means waiting until
    the teacher presses stop: it cannot fail on its own. That makes this
    flag more load-bearing than it was, not less, so a non-responsive
    model must never be recommended or sit
    first in the picker.
  - `supports_tools`: a forced `tool_choice` with a real tool schema
    actually came back as a tool call.

Both flags drift in BOTH directions and need periodic re-verification —
measured, not assumed. The 2026-12-02 re-probe of all nine entries found
three of them had flipped since the previous pass:

  - `minimaxai/minimax-m3.1-flash` was recorded as responsive AND
    tool-capable, and was recommended for `poveste`/`animatie`. It now
    hangs silently. A teacher picking the model the app itself suggested
    therefore got a dead generation and no usable error.
  - `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` and
    `stepfun-ai/step-5-preview` were recorded as failing/untested for
    tool calls. Both now return forced tool calls correctly.
  - `mistralai/mistral-large-4-1t-a52b` was grouped with the models that
    returned nothing at all. It now answers in ~5s and tool-calls fine.

So: treat `supports_tools: False` as "untested or failed," not
"incapable," and re-run the probe before trusting either flag (see
`.claude/skills/add-content-skill/SKILL.md` for a skill that uses a tool
schema).

A third property, deliberately NOT a flag here because it is a matter of
degree rather than yes/no: how much of its token budget a reasoning model
spends on hidden `reasoning_content` before it writes anything. Measured
on the `prezentare` prompt (2026-12-04, 10240 max_tokens, forced tool
call):

  - `nvidia/nemotron-3.5-lightning-30b-a3b` — the catalog default — gave
    17.5k characters of reasoning and first content only at t=62s on one
    run, and on another consumed the entire budget thinking and returned
    nothing at all (E_EMPTY_RESPONSE). Both runs, same prompt, same
    settings.
  - `nvidia/nemotron-3-ultra-550b-a55b` gave 0.9k characters of reasoning
    and first content at t=5.7s, finishing in 43s.

The forced tool call was added precisely to stop that spiral and does not
reliably do so. `routers/generate.py` therefore retries once on an empty
response (EMPTY_RESPONSE_ATTEMPTS) rather than surfacing a failure the
teacher can do nothing about — but if presentations feel slow or flaky on
the default model, Nemotron 3 Ultra is the measured-better choice for them.
"""

# Responsive models first: the picker auto-selects the first entry, so a
# non-responsive model must never lead this list.
CURATED_MODELS = [
    # Verified responsive AND tool-calling capable (forced tool_choice,
    # streamed, checked directly — see the module docstring). The first
    # three have held across both probe passes; the last three were
    # measured as tool-capable on 2026-12-02, having previously been
    # recorded as failing or untested.
    {
        # "prezentare" deliberately dropped from good_for on 2026-12-04:
        # measured spending its whole token budget on hidden reasoning for
        # that prompt (see the module docstring). Still the default and
        # still fine for the shorter skills.
        "id": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "label": "Nemotron 3.5 Lightning — echilibrat și rapid",
        "good_for": ["lectie", "poveste", "quiz", "animatie"],
        "supports_tools": True,
        "responsive": True,
    },
    {
        "id": "nvidia/nemotron-3.5-bolt-e4b",
        "label": "Nemotron 3.5 Bolt — foarte rapid, idei scurte",
        "good_for": ["quiz"],
        "supports_tools": True,
        "responsive": True,
    },
    {
        "id": "nvidia/nemotron-3-ultra-550b-a55b",
        "label": "Nemotron 3 Ultra — explicații detaliate, pedagogice",
        "good_for": ["lectie", "prezentare"],
        "supports_tools": True,
        "responsive": True,
        # Preferred by the model finder as the agents' fallback (structured
        # steps, the quiz answer checker among them) whenever it passes:
        # measured reliable on bounded JSON work (see the docstring), and a
        # human call the probe alone cannot make — left to "least
        # reasoning", it once promoted a 4B model that had marked
        # 7 + 5 = 11 in two earlier probes.
        "fallback": True,
    },
    # `good_for` stays empty for these three: tool-calling and
    # responsiveness were measured, but how good their Romanian
    # primary-school content actually is was not, and `good_for` is a
    # pedagogical recommendation — not something to infer from a
    # liveness probe.
    {
        "id": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        "label": "Nemotron 3 Nano Omni — mic, multilingv",
        "good_for": [],
        "supports_tools": True,
        "responsive": True,
    },
    {
        "id": "stepfun-ai/step-5-preview",
        "label": "Step 5 Preview — alternativă, cu function calling",
        "good_for": [],
        "supports_tools": True,
        "responsive": True,
    },
    {
        "id": "mistralai/mistral-large-4-1t-a52b",
        "label": "Mistral Large 4 — creativ, bun la povești",
        "good_for": [],
        "supports_tools": True,
        "responsive": True,
    },
    # Everything below returns no response at all (connection kept open,
    # no error, no data — not even a 4xx) against this key, instead of the
    # clean "model not found for account" a plain entitlement gap normally
    # gives. Kept selectable, since an account with different entitlements
    # may have no trouble with them, but flagged `responsive: False` so
    # the picker sorts them last and labels them — a model that hangs
    # instead of erroring leaves the UI on "generating..." for as long as
    # the teacher is willing to wait, because nothing times out any more.
    # The label in the picker is the only warning there is.
    {
        "id": "minimaxai/minimax-m3.1-flash",
        "label": "MiniMax M3.1 Flash — rapid și creativ",
        "good_for": [],
        "supports_tools": False,
        "responsive": False,
    },
    {
        "id": "moonshotai/kimi-k3.1-pro",
        "label": "Kimi K3.1 Pro — precis, bun la structuri (JSON)",
        "good_for": [],
        "supports_tools": False,
        "responsive": False,
    },
    {
        "id": "z-ai/glm-5.3-flash",
        "label": "GLM 5.3 Flash — foarte rapid",
        "good_for": [],
        "supports_tools": False,
        "responsive": False,
    },
]

# google/gemma-3-12b-it (and the smaller gemma-3-4b-it, tested as a
# candidate replacement) are both confirmed HTTP 404 "not found for
# account" as of this writing — the whole Gemma family simply isn't
# entitled on this key, not just that one model size. Removed rather than
# swapped, since there's no Gemma variant currently confirmed working here.

# Note: openai/gpt-oss-20b and deepseek-ai/deepseek-v4.1-flash were
# considered (both appear on third-party "free NVIDIA models" trackers)
# but are not present at all in this account's live GET /v1/models — adding
# them would just reproduce the gemma situation. The UI's free-text model
# ID field covers anything not listed here, including either of these if
# NVIDIA ever grants this account access.

# Catalog note: NVIDIA regularly retires and replaces hosted models. If a
# model here starts returning HTTP 410 ("end of life"), check the current
# list at GET {NVIDIA_BASE_URL}/models (no auth required) and swap in a
# replacement — the /api/models route surfaces that live list as
# `live_available` so the UI can be cross-checked against it too.

DEFAULT_MODEL_ID = CURATED_MODELS[0]["id"]

# Everything below prefers what `model_finder` *measured on this key* over
# the hand-written flags above, which are only the fallback for a model
# the finder has not probed (no probe yet, or a free-typed custom id).
# Imported lazily: this module stays a leaf that anything can import.


def default_model_id() -> str:
    """The model a generation uses when the teacher has not picked one:
    the finder's recommendation, else the curated default."""
    from . import model_finder

    return model_finder.recommended("default") or DEFAULT_MODEL_ID


def supports_tools(model_id: str) -> bool:
    """Whether `model_id` honours a forced tool_choice. Measured on this
    key when the finder has probed it; otherwise the curated flag; and
    False for anything unknown — the safe, already-proven free-text +
    JSON-extraction path."""
    from . import model_finder

    probe = model_finder.measured(model_id)
    if probe is not None:
        return bool(probe.get("supports_tools"))
    for model in CURATED_MODELS:
        if model["id"] == model_id:
            return bool(model.get("supports_tools"))
    return False


def is_responsive(model_id: str) -> bool:
    """Whether `model_id` answered at all. Measured when probed;
    otherwise the curated flag; a free-typed unknown id defaults to True:
    pre-emptively warning about an unmeasured model would be a guess."""
    from . import model_finder

    probe = model_finder.measured(model_id)
    if probe is not None:
        return bool(probe.get("responsive"))
    for model in CURATED_MODELS:
        if model["id"] == model_id:
            return bool(model.get("responsive"))
    return True
