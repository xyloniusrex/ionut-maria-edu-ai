"""Turns a small structured spec into a runnable matplotlib script that
draws one static, themed diagram for a presentation slide — the same house
pattern as `animation_templates.py`: a model only picks a template and
fills short text/numbers, the actual Python (and all layout/styling
decisions) is generated deterministically by this module, so diagram
quality never depends on a model's coding ability, and no model-authored
code ever runs.

Five templates cover the shapes of content primary-grade slides actually
have: a numeric comparison ("bar_chart"), an ordered set of steps
("process"), an unordered set of labeled components ("parts"), a single
arithmetic fact ("equation" — by far the most common shape on a math
slide, "7 + 5 = 12" with nothing else quantitative to compare it against),
and a labeled map of Romania ("map", for geography content naming real
cities/rivers/mountains — see `geo_data.py`). Emoji are deliberately not
used anywhere here — verified against this project's matplotlib/DejaVu
Sans setup, they render as missing-glyph boxes, not pictures — so each
template leans on clean typography and theme color instead (numbered
circles, not emoji, for example).

"map" is the one template where the model's own data can't be trusted at
all, not even after validation: a country's shape and its cities' real
positions are facts a model can misremember with total confidence, and a
subtly-wrong map is worse than no map. So the model never supplies
coordinates for "map" — it only names which of `geo_data.KNOWN_PLACES`'
real, pre-verified places to show; this module looks up where they
actually are.
"""

import json

from . import geo_data

MAX_BARS = 6
MAX_STEPS = 5
MAX_PARTS = 4
MAX_MAP_POINTS = 7

_TEMPLATES = {"bar_chart", "process", "parts", "equation", "map"}
_OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b}


class DiagramSpecError(ValueError):
    pass


def _text(value, max_len: int) -> str:
    """Clamps to `max_len`, cutting at the last word boundary (with a
    trailing "…") rather than mid-word — a label hard-cut mid-word (e.g.
    "picături d") reads as broken, not just short."""
    text = str(value or "").strip()
    if len(text) <= max_len:
        return text
    truncated = text[:max_len].rsplit(" ", 1)[0].rstrip(",.;:")
    return (truncated or text[:max_len]) + "…"


def normalize_spec(spec: dict) -> dict:
    """Validates and clamps a model-provided spec to safe limits. Raises
    DiagramSpecError with a message on anything malformed — callers treat
    that as "skip the diagram for this slide", never as a fatal error."""
    if not isinstance(spec, dict):
        raise DiagramSpecError("Specificația nu este un obiect JSON.")

    template = spec.get("template")
    if template not in _TEMPLATES:
        raise DiagramSpecError(f'Șablon de diagramă necunoscut: "{template}".')

    normalized = {"template": template, "title": _text(spec.get("title"), 50)}

    if template == "bar_chart":
        raw_bars = spec.get("bars") or []
        if not isinstance(raw_bars, list):
            raise DiagramSpecError('"bars" trebuie să fie o listă.')
        bars = []
        for b in raw_bars[:MAX_BARS]:
            if not isinstance(b, dict):
                continue
            label = _text(b.get("label"), 16)
            if not label:
                continue
            try:
                value = max(0.0, float(b.get("value", 0)))
            except (TypeError, ValueError):
                continue
            bars.append({"label": label, "value": value})
        if len(bars) < 2:
            raise DiagramSpecError('"bar_chart" are nevoie de cel puțin 2 bare valide.')
        normalized["bars"] = bars

    elif template == "process":
        raw_steps = spec.get("steps") or []
        if not isinstance(raw_steps, list):
            raise DiagramSpecError('"steps" trebuie să fie o listă.')
        steps = [_text(s, 36) for s in raw_steps[:MAX_STEPS] if _text(s, 36)]
        if len(steps) < 2:
            raise DiagramSpecError('"process" are nevoie de cel puțin 2 pași.')
        normalized["steps"] = steps

    elif template == "parts":
        raw_parts = spec.get("parts") or []
        if not isinstance(raw_parts, list):
            raise DiagramSpecError('"parts" trebuie să fie o listă.')
        parts = [_text(p, 28) for p in raw_parts[:MAX_PARTS] if _text(p, 28)]
        if len(parts) < 2:
            raise DiagramSpecError('"parts" are nevoie de cel puțin 2 componente.')
        normalized["parts"] = parts

    elif template == "equation":
        op = spec.get("op")
        if op not in _OPS:
            raise DiagramSpecError('"equation" are nevoie de "op" egal cu "+" sau "-".')
        try:
            a = int(spec.get("a", "x"))
            b = int(spec.get("b", "x"))
            result = int(spec.get("result", "x"))
        except (TypeError, ValueError):
            raise DiagramSpecError('"equation" are nevoie de "a", "b" și "result" întregi.')
        if not (0 <= a <= 20 and 0 <= b <= 20 and 0 <= result <= 40):
            raise DiagramSpecError('"equation" are nevoie de valori între 0 și 20 (potrivite claselor primare).')
        # The model fills this spec from text it already wrote — but a
        # model can still get its own arithmetic wrong, and a diagram that
        # confidently draws "7 + 5 = 13" would be a far more visible
        # mistake than the same typo buried in a sentence. Recomputing it
        # ourselves and rejecting a mismatch is cheap insurance.
        if _OPS[op](a, b) != result:
            raise DiagramSpecError(f'"equation" nu e corectă aritmetic: {a} {op} {b} != {result}.')
        normalized.update({"op": op, "a": a, "b": b, "result": result})

    else:  # map
        raw_points = spec.get("points") or []
        if not isinstance(raw_points, list):
            raise DiagramSpecError('"points" trebuie să fie o listă.')
        # Silently drop a name the model invented or misspelled — a
        # smaller-than-requested map is fine; a map plotting an invented
        # location as if it were real is not.
        points = [p for p in raw_points[:MAX_MAP_POINTS] if isinstance(p, str) and p in geo_data.KNOWN_PLACES]
        if not points:
            raise DiagramSpecError('"map" are nevoie de cel puțin un nume din geo_data.KNOWN_PLACES.')
        normalized["points"] = points

    return normalized


_RUNNER = r'''
import json
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import textwrap

plt.rcParams["font.family"] = "DejaVu Sans"

DATA = json.loads(__DIAGRAM_DATA_JSON__)
COLORS = json.loads(__DIAGRAM_COLORS_JSON__)
TEMPLATE = DATA["template"]
PRIMARY, ACCENT, DARK = COLORS["primary"], COLORS["accent"], COLORS["dark"]


def draw_title(ax, pad=14):
    if DATA.get("title"):
        ax.set_title(DATA["title"], fontsize=16, fontweight="bold", color=DARK, pad=pad)


def _tint(hex_color, pct):
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    r, g, b = (round(c + (255 - c) * pct) for c in (r, g, b))
    return f"#{r:02X}{g:02X}{b:02X}"


def wrap_label(text, width):
    # matplotlib's own `wrap=True` wraps to the *axes* width, not to the
    # space actually available around one label among several packed side
    # by side — with real content (longer than the short demo labels this
    # was first tuned on) that wraps each label across the whole figure
    # and overlaps its neighbors. Pre-wrapping into an explicit "\n" string
    # is the reliable fix.
    return "\n".join(textwrap.wrap(text, width=width, max_lines=2, placeholder="…"))


if TEMPLATE == "bar_chart":
    bars = DATA["bars"]
    labels = [b["label"] for b in bars]
    values = [b["value"] for b in bars]
    max_value = max(values) if values else 1

    fig, ax = plt.subplots(figsize=(6.6, 4.3))
    fig.patch.set_alpha(0)
    ax.set_facecolor("none")
    bar_artists = ax.bar(labels, values, color=ACCENT, edgecolor=PRIMARY, linewidth=1.6, width=0.58, zorder=3)
    for rect, v in zip(bar_artists, values):
        label = str(int(v)) if float(v).is_integer() else f"{v:g}"
        ax.text(
            rect.get_x() + rect.get_width() / 2, rect.get_height() + max_value * 0.04, label,
            ha="center", va="bottom", fontsize=15, fontweight="bold", color=DARK,
        )
    ax.set_ylim(0, max_value * 1.22 if max_value else 1)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.get_yaxis().set_visible(False)
    ax.tick_params(axis="x", labelsize=13, colors=DARK, length=0)
    ax.set_axisbelow(True)
    draw_title(ax)
    fig.tight_layout()
    fig.savefig("output.png", dpi=160, transparent=True)

elif TEMPLATE == "process":
    steps = DATA["steps"]
    n = len(steps)
    wrap_width = max(9, round(65 / n))

    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    fig.patch.set_alpha(0)
    ax.set_xlim(-0.3, n - 0.7)
    ax.set_ylim(0, 1)
    ax.axis("off")

    y = 0.68
    r = 0.24
    for i in range(n - 1):
        x0, x1 = i + r + 0.06, i + 1 - r - 0.06
        ax.annotate(
            "", xy=(x1, y), xytext=(x0, y),
            arrowprops=dict(arrowstyle="-|>", color=ACCENT, linewidth=2.6, mutation_scale=22),
        )
    for i, label in enumerate(steps):
        circle = plt.Circle((i, y), r, color=PRIMARY, zorder=3)
        ax.add_patch(circle)
        ax.text(i, y, str(i + 1), ha="center", va="center", fontsize=17, fontweight="bold", color="white", zorder=4)
        ax.text(i, y - r - 0.12, wrap_label(label, wrap_width), ha="center", va="top", fontsize=12, color=DARK)
    draw_title(ax, pad=2)
    fig.tight_layout()
    fig.savefig("output.png", dpi=160, transparent=True)

elif TEMPLATE == "parts":
    parts = DATA["parts"]
    n = len(parts)
    cols = 2 if n <= 4 else 3
    rows = (n + cols - 1) // cols
    wrap_width = 24 if cols == 2 else 16

    fig, ax = plt.subplots(figsize=(6.6, 2.0 * rows + 0.6))
    fig.patch.set_alpha(0)
    ax.set_xlim(0, cols)
    ax.set_ylim(0, rows)
    ax.axis("off")
    ax.invert_yaxis()

    from matplotlib.patches import FancyBboxPatch

    box_w, box_h = 0.84, 0.68
    for i, label in enumerate(parts):
        col, row = i % cols, i // cols
        cx, cy = col + 0.5, row + 0.5
        box = FancyBboxPatch(
            (cx - box_w / 2, cy - box_h / 2), box_w, box_h,
            boxstyle="round,pad=0.02,rounding_size=0.08",
            facecolor=ACCENT, edgecolor=PRIMARY, linewidth=1.8, zorder=3,
        )
        ax.add_patch(box)
        ax.text(cx, cy, wrap_label(label, wrap_width), ha="center", va="center", fontsize=13, fontweight="bold", color=DARK, zorder=4)
    draw_title(ax)
    fig.tight_layout()
    fig.savefig("output.png", dpi=160, transparent=True)

elif TEMPLATE == "equation":
    a, b, result = DATA["a"], DATA["b"], DATA["result"]
    op_glyph = "+" if DATA["op"] == "+" else "−"

    def dot_cluster(ax, cx, cy, w, h, n, color):
        shown = max(1, min(n, 20))
        cols = math.ceil(math.sqrt(shown))
        rows = math.ceil(shown / cols)
        cell_w, cell_h = w / cols, h / rows
        dot_r = min(cell_w, cell_h) * 0.36
        for i in range(shown):
            r, c = divmod(i, cols)
            dx = cx - w / 2 + cell_w * (c + 0.5)
            dy = cy - h / 2 + cell_h * (r + 0.5)
            ax.add_patch(plt.Circle((dx, dy), dot_r, color=color, zorder=3))

    fig, ax = plt.subplots(figsize=(6.0, 4.3))
    fig.patch.set_alpha(0)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")

    eq_text = f"{a} {op_glyph} {b} = {result}"
    ax.text(5, 9.1, eq_text, ha="center", va="center", fontsize=30, fontweight="bold", color=PRIMARY)
    draw_title(ax, pad=2)

    slots = [(1.7, a, ACCENT), (5, b, PRIMARY), (8.3, result, ACCENT)]
    symbols = [(3.35, op_glyph), (6.65, "=")]
    cluster_box = 2.6
    for cx, value, color in slots:
        dot_cluster(ax, cx, 5.0, cluster_box, cluster_box, value, color)
        ax.text(cx, 5.0 - cluster_box / 2 - 0.5, str(value), ha="center", va="top", fontsize=16, fontweight="bold", color=DARK)
    for cx, sym in symbols:
        ax.text(cx, 5.0, sym, ha="center", va="center", fontsize=28, fontweight="bold", color=DARK)

    fig.tight_layout()
    fig.savefig("output.png", dpi=160, transparent=True)

else:  # map
    border = DATA["border"]
    bx = [p[0] for p in border]
    by = [p[1] for p in border]

    fig, ax = plt.subplots(figsize=(6.4, 5.0))
    fig.patch.set_alpha(0)
    ax.fill(bx, by, color=_tint(ACCENT, 0.55), edgecolor=PRIMARY, linewidth=2, zorder=1)

    # Longitude degrees are narrower than latitude degrees this far north
    # (~46°) — matching the real width/height ratio keeps the outline from
    # looking stretched, which is what `ax.set_aspect('equal')` on raw
    # lon/lat would otherwise do.
    import math as _math
    ax.set_aspect(1 / _math.cos(_math.radians(sum(by) / len(by))))

    point_items = [p for p in DATA["points"] if p["kind"] != "path"]
    path_items = [p for p in DATA["points"] if p["kind"] == "path"]

    for item in path_items:
        px = [c[0] for c in item["coords"]]
        py = [c[1] for c in item["coords"]]
        ax.plot(px, py, color=PRIMARY, linewidth=2.4, zorder=2, solid_capstyle="round")
        # Label at whichever end of the river sits furthest from every
        # city point, not the midpoint — the midpoint is often right next
        # to a city the river runs past, which reads as overlap.
        endpoints = [item["coords"][0], item["coords"][-1]]

        def min_dist_to_cities(pt):
            return min((((pt[0] - c["coords"][0]) ** 2 + (pt[1] - c["coords"][1]) ** 2) for c in point_items), default=1.0)

        lx, ly = max(endpoints, key=min_dist_to_cities) if point_items else endpoints[0]
        ax.text(
            lx, ly, item["name"], fontsize=10, fontweight="bold", color=PRIMARY,
            ha="center", va="bottom", zorder=4,
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.8),
        )

    for i, item in enumerate(point_items):
        px, py = item["coords"]
        ax.plot(px, py, "o", color=ACCENT, markeredgecolor=PRIMARY, markeredgewidth=1.2, markersize=9, zorder=3)
        dx, dy = (9, 9) if i % 2 == 0 else (9, -16)
        ax.annotate(
            item["name"], (px, py), xytext=(dx, dy), textcoords="offset points",
            fontsize=10.5, fontweight="bold", color=DARK, zorder=5,
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.85),
        )

    ax.axis("off")
    draw_title(ax)
    fig.tight_layout()
    fig.savefig("output.png", dpi=160, transparent=True)
'''


def _resolve_map_points(point_names):
    resolved = []
    for name in point_names:
        coords = geo_data.KNOWN_PLACES[name]
        kind = "path" if geo_data.is_path(name) else "point"
        resolved.append({"name": name, "kind": kind, "coords": coords})
    return resolved


def build_source(spec: dict, theme_colors: dict) -> str:
    """Renders a normalized spec into a matplotlib script that writes
    "output.png" in the current directory — `theme_colors` (hex strings
    for "primary"/"accent"/"dark") is supplied by `pptx_builder`'s already-
    picked theme, not the model, so the diagram always matches the deck
    it's going into. For "map", the border polygon and each named place's
    real coordinates (see `geo_data.py`) are resolved and embedded here —
    the sandboxed script itself only ever sees plain numbers, never an
    import of this app's own code."""
    data = dict(spec)
    if spec["template"] == "map":
        data["border"] = geo_data.ROMANIA_BORDER
        data["points"] = _resolve_map_points(spec["points"])
    data_json = json.dumps(data, ensure_ascii=False)
    colors_json = json.dumps(theme_colors, ensure_ascii=False)
    return _RUNNER.replace("__DIAGRAM_DATA_JSON__", repr(data_json)).replace(
        "__DIAGRAM_COLORS_JSON__", repr(colors_json)
    )
