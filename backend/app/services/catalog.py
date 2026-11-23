"""Curated catalog of NVIDIA-hosted models that work well for this app.

The IDs match NVIDIA's OpenAI-compatible endpoint (integrate.api.nvidia.com).
Users can pick any of these from the UI; the backend will also try to merge
in whatever the account actually has access to at /v1/models.
"""

CURATED_MODELS = [
    {
        "id": "moonshotai/kimi-k3.1-pro",
        "label": "Kimi K3.1 Pro — precis, bun la structuri (JSON)",
        "good_for": ["prezentare", "animatie", "quiz"],
    },
    {
        "id": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "label": "Nemotron 3.5 Lightning — echilibrat și rapid",
        "good_for": ["lectie", "poveste", "quiz", "prezentare"],
    },
    {
        "id": "nvidia/nemotron-3.5-bolt-e4b",
        "label": "Nemotron 3.5 Bolt — foarte rapid, idei scurte",
        "good_for": ["quiz"],
    },
    {
        "id": "nvidia/nemotron-3-ultra-550b-a55b",
        "label": "Nemotron 3 Ultra — explicații detaliate, pedagogice",
        "good_for": ["lectie", "prezentare"],
    },
    {
        "id": "mistralai/mistral-large-4-1t-a52b",
        "label": "Mistral Large 4 — creativ, bun la povești",
        "good_for": ["poveste", "animatie"],
    },
    {
        "id": "google/gemma-3-12b-it",
        "label": "Gemma 3 12B — simplu și clar pentru copii mici",
        "good_for": ["lectie", "quiz"],
    },
    {
        "id": "z-ai/glm-5.3-flash",
        "label": "GLM 5.3 Flash — foarte rapid",
        "good_for": ["quiz", "lectie"],
    },
    {
        "id": "minimaxai/minimax-m3.1-flash",
        "label": "MiniMax M3.1 Flash — rapid și creativ",
        "good_for": ["poveste", "animatie"],
    },
]

# Note: DeepSeek has no model hosted on NVIDIA's integrate.api.nvidia.com
# catalog as of writing (verified directly against GET /v1/models) — the two
# "*-flash" entries above are the closest fast/modern equivalents actually
# available through this API. The UI also offers a free-text model ID field
# for anything not listed here (including a DeepSeek model, if NVIDIA adds
# one later).

# Catalog note: NVIDIA regularly retires and replaces hosted models. If a
# model here starts returning HTTP 410 ("end of life"), check the current
# list at GET {NVIDIA_BASE_URL}/models (no auth required) and swap in a
# replacement — the /api/models route surfaces that live list as
# `live_available` so the UI can be cross-checked against it too.

DEFAULT_MODEL_ID = CURATED_MODELS[0]["id"]
