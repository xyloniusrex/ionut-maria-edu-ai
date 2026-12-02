"""Turns a small structured JSON spec into a runnable matplotlib script.

Animations used to depend on the model *writing* correct matplotlib/
FuncAnimation code — fine for strong coding models, but it means weaker (or
simply non-code-oriented) models produce animations that fail in the
sandbox. Here the model only has to pick one of a few templates and fill in
short text/numbers (the same kind of structured-JSON task it already does
fine for quizzes and presentation outlines) — the actual Python is generated
deterministically by this module, so animation quality no longer depends on
the chosen model's coding ability at all.

The generated source still goes through the existing
`python_sandbox.run_animation_code` — same isolation, same "output.gif"
contract — so nothing about the execution/security story changes.
"""

import json

MAX_STEPS = 6
MAX_ITEMS = 12
MAX_BARS = 6

_TEMPLATES = {"sequence", "counting", "bar_growth"}


class AnimationSpecError(ValueError):
    pass


def _text(value, max_len: int) -> str:
    return str(value or "").strip()[:max_len]


def normalize_spec(spec: dict) -> dict:
    """Validates and clamps a model-provided spec to safe limits. Raises
    AnimationSpecError with a Romanian, user-facing message on anything
    malformed."""
    if not isinstance(spec, dict):
        raise AnimationSpecError("Răspunsul modelului nu este un obiect JSON.")

    template = spec.get("template")
    if template not in _TEMPLATES:
        raise AnimationSpecError(
            f'Șablon de animație necunoscut: "{template}". Trebuie să fie unul dintre '
            '"sequence", "counting", "bar_growth".'
        )

    normalized = {
        "template": template,
        "title": _text(spec.get("title"), 60) or "Animație educațională",
        "caption": _text(spec.get("caption"), 90),
    }

    if template == "sequence":
        raw_steps = spec.get("steps") or []
        if not isinstance(raw_steps, list):
            raise AnimationSpecError('"steps" trebuie să fie o listă.')
        steps = [
            {"emoji": _text(s.get("emoji"), 4) or "⭐", "label": _text(s.get("label"), 40)}
            for s in raw_steps[:MAX_STEPS]
            if isinstance(s, dict) and _text(s.get("label"), 40)
        ]
        if not steps:
            raise AnimationSpecError('Animația "sequence" are nevoie de cel puțin un pas cu "label".')
        normalized["steps"] = steps

    elif template == "counting":
        items = spec.get("items")
        if not isinstance(items, dict):
            raise AnimationSpecError('"items" trebuie să fie un obiect {"emoji", "count"}.')
        try:
            count = int(items.get("count", 0))
        except (TypeError, ValueError):
            count = 0
        normalized["items"] = {
            "emoji": _text(items.get("emoji"), 4) or "🍎",
            "count": max(1, min(count, MAX_ITEMS)),
        }

    else:  # bar_growth
        raw_bars = spec.get("bars") or []
        if not isinstance(raw_bars, list):
            raise AnimationSpecError('"bars" trebuie să fie o listă.')
        bars = []
        for b in raw_bars[:MAX_BARS]:
            if not isinstance(b, dict):
                continue
            label = _text(b.get("label"), 20)
            if not label:
                continue
            try:
                value = max(0.0, float(b.get("value", 0)))
            except (TypeError, ValueError):
                value = 0.0
            bars.append({"label": label, "value": value})
        if not bars:
            raise AnimationSpecError('Animația "bar_growth" are nevoie de cel puțin o bară cu "label" și "value".')
        normalized["bars"] = bars

    return normalized


_RUNNER = r'''
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation

DATA = json.loads(__ANIMATION_DATA_JSON__)
TEMPLATE = DATA["template"]

fig, ax = plt.subplots(figsize=(6, 4))
fig.patch.set_facecolor("#fff8f0")


def draw_title():
    ax.set_title(DATA["title"], fontsize=15, fontweight="bold", color="#2d2d2d")
    if DATA.get("caption"):
        ax.text(0.5, -0.1, DATA["caption"], transform=ax.transAxes, ha="center", fontsize=10, color="#555555")


if TEMPLATE == "sequence":
    steps = DATA["steps"]
    n = len(steps)

    def frame(i):
        ax.clear()
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.axis("off")
        step = steps[i % n]
        ax.text(0.5, 0.55, step["emoji"], ha="center", va="center", fontsize=60)
        ax.text(0.5, 0.18, step["label"], ha="center", va="center", fontsize=14, color="#2d2d2d", wrap=True)
        draw_title()

    frame_count = n * 4

elif TEMPLATE == "counting":
    info = DATA["items"]
    count = info["count"]
    emoji = info["emoji"]

    def frame(i):
        ax.clear()
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.axis("off")
        shown = min(i + 1, count)
        for idx in range(shown):
            x = 0.08 + (idx % 6) * 0.16
            y = 0.55 - (idx // 6) * 0.25
            ax.text(x, y, emoji, ha="center", va="center", fontsize=28)
        ax.text(0.5, 0.88, str(shown), ha="center", va="center", fontsize=36, fontweight="bold", color="#d1495b")
        draw_title()

    frame_count = count + 6

else:  # bar_growth
    bars = DATA["bars"]
    labels = [b["label"] for b in bars]
    values = [b["value"] for b in bars]
    max_value = max(values) if values else 1
    growth_frames = 20

    def frame(i):
        ax.clear()
        fraction = min(1.0, (i + 1) / growth_frames)
        heights = [v * fraction for v in values]
        ax.bar(labels, heights, color="#4c8bf5")
        ax.set_ylim(0, (max_value * 1.15) if max_value else 1)
        draw_title()

    frame_count = growth_frames + 6

ani = animation.FuncAnimation(fig, frame, frames=frame_count, interval=150)
ani.save("output.gif", writer="pillow", fps=8)
'''


def build_source(spec: dict) -> str:
    """Renders a normalized spec into a matplotlib script following the
    same contract hand-written animation code already used: write the
    result to "output.gif" in the current directory."""
    data_json = json.dumps(spec, ensure_ascii=False)
    return _RUNNER.replace("__ANIMATION_DATA_JSON__", repr(data_json))
