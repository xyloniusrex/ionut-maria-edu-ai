"""Per-subject visual themes for generated .pptx decks: a color palette, a
Romanian-keyword matcher that picks a theme from the outline's own text (no
schema change needed — `pptx_builder` has only title/subtitle/heading
strings to go on), and PIL-rendered illustrations (a title-slide "hero"
panel and a small round corner badge) built from flat-icon silhouettes
instead of photos, so every deck gets real embedded pictures with zero
external APIs, no extra dependencies, and no flaky network calls.
"""

from __future__ import annotations

import io
import math
import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw
from pptx.dml.color import RGBColor

from . import settings_store

RGB = Tuple[int, int, int]


@dataclass(frozen=True)
class Theme:
    motif: str
    label: str
    primary: RGB
    accent: RGB
    dark: RGB  # for body text on light backgrounds


THEMES: List[Theme] = [
    Theme("matematica", "Matematică", (0x25, 0x41, 0xB2), (0xFF, 0xC4, 0x3D), (0x16, 0x1B, 0x3A)),
    Theme("romana", "Limba română", (0xB2, 0x3A, 0x48), (0xF2, 0xCC, 0x8F), (0x2A, 0x14, 0x17)),
    Theme("stiinte", "Științe", (0x16, 0x8A, 0x7A), (0xF4, 0xD3, 0x5E), (0x0E, 0x2B, 0x27)),
    Theme("istorie", "Istorie", (0x8C, 0x5E, 0x2E), (0xE0, 0xA9, 0x6D), (0x2B, 0x1C, 0x0D)),
    Theme("geografie", "Geografie", (0x1C, 0x7C, 0x54), (0x8B, 0xE8, 0x9A), (0x0E, 0x29, 0x1C)),
    Theme("muzica", "Muzică", (0x5B, 0x21, 0xA6), (0xFF, 0x8F, 0xAB), (0x22, 0x0F, 0x38)),
    Theme("arte", "Arte", (0xC2, 0x3B, 0x5A), (0xFF, 0xD9, 0x72), (0x30, 0x12, 0x1C)),
    Theme("sport", "Educație fizică", (0xD9, 0x5A, 0x2B), (0x2E, 0xC4, 0xB6), (0x30, 0x17, 0x0B)),
    Theme("general", "General", (0x3F, 0x37, 0xC9), (0xFF, 0xB8, 0x00), (0x1A, 0x1A, 0x2E)),
]

_DEFAULT_THEME = THEMES[-1]

_KEYWORDS = {
    "matematica": ["matemat", "numar", "numer", "adunar", "scader", "inmultir", "impartir", "geometri", "calcul", "fractie", "fractii"],
    "romana": ["limba roman", "liter", "cuvint", "cuvant", "citire", "gramatic", "alfabet", "comunicare", "povest", "text"],
    "stiinte": ["stiint", "natura", "animal", "plant", "corpul", "aerul", "mediul", "biologi", "fizic", "chimi"],
    # "romani"/"roman" deliberately excluded: folded "românia"/"românii" both
    # start with those same letters, so either would misfire on any
    # geography or civics title that just mentions the country's name.
    "istorie": ["istorie", "istoric", "trecut", "dacii", "stefan cel mare", "mihai viteazul", "domnitor", "razboi", "medieval"],
    "geografie": ["geografie", "harta", "munte", "continent", "relief", "clima", "ocean"],
    "muzica": ["muzic", "cantec", "ritm", "instrument", "nota muzical", "melodi"],
    "arte": ["arta", "arte vizuale", "desen", "pictur", "culoare", "creativ", "abilitati practice"],
    "sport": ["sport", "educatie fizica", "miscare", "echipa", "antrenament"],
}


def _ascii_fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def pick_theme(*texts: str) -> Theme:
    """Picks a theme by matching Romanian subject keywords in the given
    strings (diacritic-insensitive); falls back to a stable hash-of-text
    pick among all themes so untagged topics still get visual variety
    instead of always landing on the same default.

    Single-word keywords match by whole-token prefix (not "anywhere in the
    text"), since plain substring search lets unrelated words collide —
    e.g. folded "românia" and "românii" ("the Romans") share a six-letter
    prefix, so a bare "roman" keyword would fire on any title that just
    names the country. Keywords containing a space are matched as a
    literal phrase instead, since a multi-word phrase can't cross an
    unrelated word boundary the same way."""
    joined = _ascii_fold(" ".join(t for t in texts if t))
    tokens = re.findall(r"[a-z0-9]+", joined)
    for theme in THEMES[:-1]:
        for kw in _KEYWORDS[theme.motif]:
            if " " in kw:
                if kw in joined:
                    return theme
            elif any(tok.startswith(kw) for tok in tokens):
                return theme
    if not joined.strip():
        return _DEFAULT_THEME
    index = sum(ord(c) for c in joined) % len(THEMES)
    return THEMES[index]


def theme_choices() -> List[dict]:
    """The picker options for the deck house-style setting: "auto" (keep
    the per-subject keyword matching) plus one entry per motif."""
    return [{"value": "auto", "label": "Automat (după materie)"}] + [
        {"value": t.motif, "label": t.label} for t in THEMES
    ]


def parse_hex(value: str) -> Optional[RGB]:
    """Parses "#rgb"/"#rrggbb" into an RGB tuple; None for anything else.
    Stored color overrides are already validated by `settings_store`, so
    this only has to be total, not strict."""
    if not value:
        return None
    text = value.strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        return None
    try:
        return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
    except ValueError:
        return None


def apply_deck_style(theme: Theme, deck: dict) -> Theme:
    """Overlays the teacher's house-style color overrides on `theme`. A
    primary override also re-derives `dark` from that hue, since `dark` is
    only ever used for body text that has to sit next to the primary — a
    stale subject-default would clash with a custom brand color."""
    primary = parse_hex(deck.get("primary_color", "")) or theme.primary
    accent = parse_hex(deck.get("accent_color", "")) or theme.accent
    dark = shade(primary, 0.78) if parse_hex(deck.get("primary_color", "")) else theme.dark
    if (primary, accent, dark) == (theme.primary, theme.accent, theme.dark):
        return theme
    return Theme(theme.motif, theme.label, primary, accent, dark)


def resolve_theme(*texts: str, deck: Optional[dict] = None) -> Theme:
    """The theme a deck is actually rendered with: the house style from
    settings first (a pinned motif and/or color overrides), falling back to
    `pick_theme`'s per-subject keyword matching for whatever the teacher
    left on "auto". Every .pptx-producing path goes through here, so one
    saved setting applies to the file, its preview, and its diagrams
    alike."""
    deck = settings_store.get_deck_settings() if deck is None else deck
    pinned = deck.get("theme", "auto")
    theme = next((t for t in THEMES if t.motif == pinned), None) or pick_theme(*texts)
    return apply_deck_style(theme, deck)


def theme_colors_dict(*texts: str, deck: Optional[dict] = None) -> dict:
    """`resolve_theme`, serialized as hex strings — the shape every caller that
    hands theme colors across a process/HTTP boundary (a sandboxed diagram
    script, the frontend's presentation preview) actually needs, so the
    keyword-matching logic in `pick_theme` stays in exactly one place.

    `deck` matters when the house style being rendered with is not the one
    saved in settings — notably a per-subject effective deck (see
    `subjects.effective_deck`), which pins the subject's own palette.
    Left out, the saved settings are read, as before."""
    theme = resolve_theme(*texts, deck=deck)
    return {
        "primary": hex_color(theme.primary),
        "accent": hex_color(theme.accent),
        "dark": hex_color(theme.dark),
        "motif": theme.motif,
        "label": theme.label,
    }


def mix(c1: RGB, c2: RGB, t: float) -> RGB:
    """Linear-interpolates between two RGB tuples; t=0 -> c1, t=1 -> c2."""
    t = max(0.0, min(1.0, t))
    return tuple(round(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))  # type: ignore[return-value]


def tint(c: RGB, pct: float) -> RGB:
    """Lightens `c` toward white by `pct` (0-1)."""
    return mix(c, (255, 255, 255), pct)


def shade(c: RGB, pct: float) -> RGB:
    """Darkens `c` toward black by `pct` (0-1)."""
    return mix(c, (0, 0, 0), pct)


def rgb_color(c: RGB) -> RGBColor:
    return RGBColor(*c)


def hex_color(c: RGB) -> str:
    return "#{:02X}{:02X}{:02X}".format(*c)


# --- flat-icon silhouettes, one per motif, drawn with plain PIL primitives ---


def _star_points(cx: float, cy: float, outer_r: float, inner_r: float, points: int = 5) -> List[Tuple[float, float]]:
    pts = []
    for i in range(points * 2):
        r = outer_r if i % 2 == 0 else inner_r
        angle = math.pi / points * i - math.pi / 2
        pts.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return pts


def _draw_icon(draw: "ImageDraw.ImageDraw", motif: str, box: Tuple[int, int, int, int], fg: RGB) -> None:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    cx, cy = x0 + w / 2, y0 + h / 2
    fg_a = fg + (255,) if len(fg) == 3 else fg

    if motif == "matematica":
        draw.rounded_rectangle((x0, y0 + h * 0.1, x1, y1), radius=w * 0.08, fill=fg_a)
        draw.rectangle((x0 + w * 0.15, y0 + h * 0.2, x1 - w * 0.15, y0 + h * 0.42), fill=(255, 255, 255, 230))
        btn_r = w * 0.07
        for row in range(2):
            for col in range(3):
                bx = x0 + w * 0.2 + col * w * 0.22
                by = y0 + h * 0.58 + row * h * 0.2
                draw.ellipse((bx - btn_r, by - btn_r, bx + btn_r, by + btn_r), fill=(255, 255, 255, 200))
    elif motif == "romana":
        draw.polygon([(cx, y0 + h * 0.12), (x0, y0 + h * 0.28), (x0, y1 - h * 0.05), (cx, y1 - h * 0.18)], fill=fg_a)
        draw.polygon([(cx, y0 + h * 0.12), (x1, y0 + h * 0.28), (x1, y1 - h * 0.05), (cx, y1 - h * 0.18)], fill=fg_a)
        for i in range(3):
            ly = y0 + h * 0.4 + i * h * 0.14
            draw.line((x0 + w * 0.12, ly, cx - w * 0.06, ly), fill=(255, 255, 255, 220), width=max(2, int(w * 0.02)))
            draw.line((cx + w * 0.06, ly, x1 - w * 0.12, ly), fill=(255, 255, 255, 220), width=max(2, int(w * 0.02)))
    elif motif == "stiinte":
        draw.polygon(
            [(cx - w * 0.1, y0), (cx + w * 0.1, y0), (cx + w * 0.22, y0 + h * 0.5), (cx - w * 0.22, y0 + h * 0.5)],
            fill=fg_a,
        )
        draw.ellipse((x0 + w * 0.06, y0 + h * 0.35, x1 - w * 0.06, y1), fill=fg_a)
        for dx, dy, r in ((-0.05, 0.62, 0.05), (0.08, 0.72, 0.035), (-0.12, 0.8, 0.03)):
            bx, by = cx + dx * w, y0 + dy * h
            draw.ellipse((bx - r * w, by - r * w, bx + r * w, by + r * w), fill=(255, 255, 255, 200))
    elif motif == "istorie":
        draw.polygon([(x0, y0 + h * 0.2), (cx, y0), (x1, y0 + h * 0.2)], fill=fg_a)
        draw.rectangle((x0 + w * 0.08, y0 + h * 0.2, x1 - w * 0.08, y0 + h * 0.3), fill=fg_a)
        draw.rectangle((cx - w * 0.1, y0 + h * 0.3, cx + w * 0.1, y1 - h * 0.15), fill=fg_a)
        draw.rectangle((x0, y1 - h * 0.15, x1, y1), fill=fg_a)
    elif motif == "geografie":
        draw.ellipse((x0, y0, x1, y1), fill=fg_a)
        draw.ellipse((cx - w * 0.12, y0, cx + w * 0.12, y1), outline=(255, 255, 255, 210), width=max(2, int(w * 0.03)))
        draw.line((x0, cy, x1, cy), fill=(255, 255, 255, 210), width=max(2, int(w * 0.03)))
        draw.arc((x0 - w * 0.1, y0 + h * 0.15, x1 + w * 0.1, y1 - h * 0.15), 200, 340, fill=(255, 255, 255, 180), width=max(2, int(w * 0.03)))
    elif motif == "muzica":
        draw.ellipse((x0, y0 + h * 0.62, x0 + w * 0.42, y1), fill=fg_a)
        draw.rectangle((x0 + w * 0.36, y0, x0 + w * 0.46, y0 + h * 0.75), fill=fg_a)
        draw.polygon(
            [(x0 + w * 0.46, y0), (x1, y0 + h * 0.12), (x1, y0 + h * 0.4), (x0 + w * 0.46, y0 + h * 0.3)], fill=fg_a
        )
    elif motif == "arte":
        draw.ellipse((x0, y0 + h * 0.08, x1, y1), fill=fg_a)
        hole_w, hole_h = w * 0.22, h * 0.2
        draw.ellipse((cx - hole_w / 2, cy + h * 0.08, cx + hole_w / 2, cy + h * 0.08 + hole_h), fill=(0, 0, 0, 0))
        for dx, dy, col in (
            (-0.22, -0.12, (255, 255, 255, 230)),
            (0.0, -0.22, (255, 220, 120, 230)),
            (0.22, -0.1, (255, 255, 255, 230)),
            (0.12, 0.05, (255, 255, 255, 180)),
        ):
            r = w * 0.07
            bx, by = cx + dx * w, cy + dy * h
            draw.ellipse((bx - r, by - r, bx + r, by + r), fill=col)
    elif motif == "sport":
        draw.ellipse((x0, y0, x1, y1), fill=fg_a)
        r = w * 0.17
        draw.polygon(_star_points(cx, cy, r, r * 0.4, 5), fill=(255, 255, 255, 220))
        for ang in range(0, 360, 72):
            rad = math.radians(ang)
            bx, by = cx + math.cos(rad) * w * 0.32, cy + math.sin(rad) * h * 0.32
            br = w * 0.07
            draw.polygon(_star_points(bx, by, br, br * 0.4, 5), outline=(255, 255, 255, 200), width=2)
    else:
        r_outer, r_inner = w * 0.48, w * 0.2
        draw.polygon(_star_points(cx, cy, r_outer, r_inner, 5), fill=fg_a)


def _soft_blobs(img: Image.Image, colors: List[RGB], seed: int) -> None:
    """Scatters a handful of large, softly-tinted translucent circles over
    `img` (RGBA) for depth — positions/radii derived from `seed` so the
    same theme+size always renders the same layout."""
    w, h = img.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    rng_state = seed
    for i, color in enumerate(colors):
        rng_state = (rng_state * 1103515245 + 12345) & 0x7FFFFFFF
        fx = (rng_state % 1000) / 1000.0
        rng_state = (rng_state * 1103515245 + 12345) & 0x7FFFFFFF
        fy = (rng_state % 1000) / 1000.0
        cx, cy = w * (0.15 + fx * 0.7), h * (0.1 + fy * 0.85)
        radius = min(w, h) * (0.18 + 0.1 * ((i + 1) / len(colors)))
        alpha = 55 + (i * 15) % 60
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=color + (alpha,))
    img.alpha_composite(overlay)


def render_hero(
    theme: Theme,
    width: int,
    height: int,
    top: Optional[RGB] = None,
    bottom: Optional[RGB] = None,
) -> io.BytesIO:
    """A portrait illustration for the title/closing slide: a vertical
    gradient in the theme's colors, a few soft decorative blobs, and a
    large flat icon silhouette matching the subject — returned as PNG
    bytes ready for `shapes.add_picture`.

    `top`/`bottom` let the caller pick the gradient's range. `pptx_builder`
    passes a deliberately darker one than the slide background the panel
    butts against: an earlier version used primary -> shade(0.45), close
    enough to the background's own gradient to look like it should
    continue it, but drawn on a different axis — so the join read as a
    rendering seam rather than as the edge of a panel."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 255))
    top = theme.primary if top is None else top
    bottom = shade(theme.primary, 0.45) if bottom is None else bottom
    for y in range(height):
        t = y / max(1, height - 1)
        row_color = mix(top, bottom, t)
        ImageDraw.Draw(img).line((0, y, width, y), fill=row_color + (255,))

    _soft_blobs(img, [tint(theme.accent, 0.1), theme.accent, tint(theme.primary, 0.3)], seed=sum(theme.primary))

    icon_size = int(min(width, height) * 0.5)
    box = (
        (width - icon_size) // 2,
        int(height * 0.32) - icon_size // 2,
        (width - icon_size) // 2 + icon_size,
        int(height * 0.32) - icon_size // 2 + icon_size,
    )
    _draw_icon(ImageDraw.Draw(img), theme.motif, box, (255, 255, 255))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def render_badge(theme: Theme, size: int) -> io.BytesIO:
    """A small round badge (transparent outside the circle) with the
    theme's icon — used as a repeating corner decoration on content
    slides, so it reads as a real picture object, not a vector shape."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((0, 0, size, size), fill=theme.primary + (255,))
    draw.ellipse((size * 0.04, size * 0.04, size * 0.96, size * 0.96), outline=theme.accent + (255,), width=max(2, size // 40))
    inset = size * 0.22
    _draw_icon(draw, theme.motif, (int(inset), int(inset), int(size - inset), int(size - inset)), (255, 255, 255))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
