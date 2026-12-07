"""Deterministic "will this text fit?" arithmetic, shared by the .pptx
builder and (mirrored, character for character) by the frontend's slide
editor.

Why this exists at all: `pptx_builder` used to hand PowerPoint
`MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE`, which writes a bare `<a:normAutofit/>`
with no `fontScale`. python-pptx does not compute that scale, and
PowerPoint only recomputes it when the text is *edited* — not when the
file is opened. So the first time a teacher opened a generated deck, a
slide whose bullets didn't fit rendered at full size and spilled off the
bottom, over the footer and past the slide edge. (LibreOffice recomputes
eagerly, which is exactly why the bug was invisible in a headless render.)

The fix is to do PowerPoint's job ourselves: measure the text, pick a font
size that actually fits, and write that size into the run. `normAutofit`
stays on as a safety net for the cases this estimate gets wrong, but the
first render is now correct everywhere.

The measurement is a per-character advance-width table rather than a real
font rasterization, for one reason: the frontend slide editor has to reach
the *same* answer so its preview matches the saved file, and plain
arithmetic over a shared table ports to TypeScript exactly, while a
FreeType measurement does not. The table is Calibri's real advance widths
(`CHAR_WIDTHS`, em units), scaled per family by `FAMILY_SCALE` — validated
against a rendered deck to ~1% per line.

`manifest()` is what crosses the HTTP boundary to the editor; keep it and
`frontend/src/slideFit.ts` in step.
"""

from __future__ import annotations

import unicodedata
from typing import Sequence, Tuple

# Calibri advance widths in em units (the font's own hmtx/2048), for every
# character Romanian primary-school material actually produces. Diacritics
# are not listed: a composed "ă"/"ș"/"ț" has the same advance as its base
# letter, so `_char_width` folds to the base and looks that up instead.
CHAR_WIDTHS = {
    " ": 0.226, "!": 0.302, '"': 0.407, "#": 0.819, "$": 0.498, "%": 0.715,
    "&": 0.738, "'": 0.218, "(": 0.304, ")": 0.304, "*": 0.448, "+": 0.498,
    ",": 0.221, "-": 0.306, ".": 0.221, "/": 0.400,
    "0": 0.507, "1": 0.507, "2": 0.507, "3": 0.507, "4": 0.507,
    "5": 0.507, "6": 0.507, "7": 0.507, "8": 0.507, "9": 0.507,
    ":": 0.221, ";": 0.221, "<": 0.498, "=": 0.498, ">": 0.498, "?": 0.406,
    "@": 0.872,
    "A": 0.579, "B": 0.546, "C": 0.525, "D": 0.605, "E": 0.472, "F": 0.451,
    "G": 0.618, "H": 0.627, "I": 0.258, "J": 0.264, "K": 0.517, "L": 0.429,
    "M": 0.900, "N": 0.655, "O": 0.669, "P": 0.521, "Q": 0.669, "R": 0.541,
    "S": 0.473, "T": 0.496, "U": 0.626, "V": 0.566, "W": 0.892, "X": 0.504,
    "Y": 0.473, "Z": 0.473,
    "[": 0.304, "\\": 0.400, "]": 0.304, "_": 0.498,
    "a": 0.479, "b": 0.525, "c": 0.421, "d": 0.525, "e": 0.498, "f": 0.306,
    "g": 0.471, "h": 0.525, "i": 0.230, "j": 0.230, "k": 0.455, "l": 0.230,
    "m": 0.800, "n": 0.525, "o": 0.527, "p": 0.525, "q": 0.525, "r": 0.349,
    "s": 0.391, "t": 0.335, "u": 0.525, "v": 0.453, "w": 0.715, "x": 0.433,
    "y": 0.453, "z": 0.396,
    "„": 0.407, "”": 0.407, "“": 0.407, "–": 0.498, "—": 0.996,
    "…": 0.663, "’": 0.218, "«": 0.455, "»": 0.455,
}

# Anything not in the table (an emoji a model slipped in, a rarer symbol)
# is charged a generous-but-not-absurd average, since guessing low here is
# what causes overflow.
DEFAULT_CHAR_WIDTH = 0.52

# Every width above is Calibri's. A different family is the same table
# times one number — the ratio of its average lowercase advance to
# Calibri's. Only the families `SettingsPanel.FONT_CHOICES` offers need an
# entry; anything else falls back to 1.10, i.e. "assume wider than
# Calibri", because under-estimating is the failure that overflows.
FAMILY_SCALE = {
    "calibri": 1.00,
    "segoe ui": 1.05,
    "trebuchet ms": 1.06,
    "times new roman": 0.98,
    "georgia": 1.10,
    "tahoma": 1.08,
    "arial": 1.13,
    "helvetica": 1.13,
    "comic sans ms": 1.12,
    "verdana": 1.20,
}
DEFAULT_FAMILY_SCALE = 1.10

# Bold runs are wider than regular in every family here. Applied to the
# whole paragraph rather than per-run: a bullet's **bold** span is short,
# and tracking runs separately would have to be mirrored exactly in the
# editor for no real gain in accuracy.
BOLD_SCALE = 1.04

# A margin over the measured width before deciding a line wraps. Covers
# kerning the table doesn't model and a renderer that rounds advances up.
# Measured against a real render, the per-line error is ~1%; 6% is
# comfortably past it.
SAFETY = 1.06

# Headings get a much wider margin, because the cost of being wrong is
# asymmetric. A body estimate that is one line short just leaves a gap —
# the box has room below. A heading estimate that is one line short pushes
# a third line out of the 1.35" header band, where it is clipped by the
# accent strip. 18% also absorbs a font substitution: a deck names
# Calibri, and a machine without it (any Linux, some macOS) renders in
# something 10-15% wider, which is exactly enough to turn two lines into
# three.
HEADING_SAFETY = 1.18

# PowerPoint's single line spacing for these families, as a multiple of
# the font size — measured off a rendered deck (20pt text, 24pt baselines).
LINE_HEIGHT = 1.2

# The default internal padding of a PowerPoint text placeholder, inches:
# lIns/rIns = 0.1", tIns/bIns = 0.05". Not overridden anywhere in
# `pptx_builder` except the content slide's title, which passes its own.
INSET_X = 0.1
INSET_Y = 0.05

# The body placeholder's level-1 bullet indent, inches — `marL="342900"`
# in the default template's master (342900 EMU). The bullet glyph hangs
# into it, so the text column is this much narrower than the shape.
BULLET_INDENT = 0.375

# `spcBef` for a level-1 body paragraph is 20% of its font size (also from
# the master). PowerPoint absorbs it on the first paragraph of a frame.
SPACE_BEFORE_RATIO = 0.20


def _char_width(ch: str) -> float:
    if ch in CHAR_WIDTHS:
        return CHAR_WIDTHS[ch]
    base = unicodedata.normalize("NFKD", ch)[:1]
    return CHAR_WIDTHS.get(base, DEFAULT_CHAR_WIDTH) if base else DEFAULT_CHAR_WIDTH


def family_scale(font: str) -> float:
    return FAMILY_SCALE.get((font or "").strip().lower(), DEFAULT_FAMILY_SCALE)


def text_width_em(text: str, font: str = "Calibri", bold: bool = False) -> float:
    """Width of `text` set in `font`, in em (multiples of the font size)."""
    total = sum(_char_width(ch) for ch in text)
    return total * family_scale(font) * (BOLD_SCALE if bold else 1.0)


def line_count(
    text: str,
    width_in: float,
    size_pt: float,
    font: str = "Calibri",
    bold: bool = False,
    safety: float = SAFETY,
) -> int:
    """How many lines `text` wraps to inside `width_in` inches at
    `size_pt`. Greedy word wrap, the same algorithm every renderer uses;
    a single word longer than the column occupies its own line rather
    than being broken, which is also what PowerPoint does by default."""
    if not text.strip():
        return 1
    column_em = (width_in * 72.0) / max(size_pt, 1.0) / safety
    if column_em <= 0:
        return 1

    lines = 1
    current = 0.0
    space = _char_width(" ") * family_scale(font)
    for word in text.split():
        word_em = text_width_em(word, font, bold)
        advance = word_em if current == 0.0 else space + word_em
        if current + advance <= column_em or current == 0.0:
            current += advance
        else:
            lines += 1
            current = word_em
    return lines


def block_height_in(
    paragraphs: Sequence[str],
    width_in: float,
    size_pt: float,
    font: str = "Calibri",
    space_after_pt: float = 0.0,
    bold: bool = False,
) -> float:
    """Total height, in inches, of `paragraphs` rendered as a bulleted
    body at `size_pt` — wrapped lines plus PowerPoint's own `spcBef`
    (20% of the size, skipped on the first paragraph) and our `spcAft`."""
    if not paragraphs:
        return 0.0
    total_pt = 0.0
    for i, text in enumerate(paragraphs):
        lines = line_count(text, width_in, size_pt, font, bold)
        total_pt += lines * size_pt * LINE_HEIGHT
        if i > 0:
            total_pt += size_pt * SPACE_BEFORE_RATIO
        if i < len(paragraphs) - 1:
            total_pt += space_after_pt
    return total_pt / 72.0


def fit_body_size(
    bullets: Sequence[str],
    box_w_in: float,
    box_h_in: float,
    base_pt: int,
    font: str = "Calibri",
    space_after_pt: float = 14.0,
    min_pt: int = 11,
) -> Tuple[int, float, bool]:
    """The largest size at or below `base_pt` at which `bullets` fit the
    body placeholder `box_w_in` x `box_h_in`.

    Returns `(size_pt, space_after_pt, overflows)`. `space_after_pt`
    shrinks with the font (keeping the paragraph rhythm proportional
    rather than leaving 14pt gaps between 11pt lines), and `overflows` is
    True when even `min_pt` doesn't fit — the caller still renders, but
    the editor can warn the teacher that this slide has too much text.
    """
    text_w = max(box_w_in - 2 * INSET_X - BULLET_INDENT, 0.5)
    text_h = max(box_h_in - 2 * INSET_Y, 0.5)

    for size in range(int(base_pt), min_pt - 1, -1):
        gap = space_after_pt * size / float(base_pt)
        if block_height_in(bullets, text_w, size, font, gap) <= text_h:
            return size, round(gap, 1), False
    return min_pt, round(space_after_pt * min_pt / float(base_pt), 1), True


def fit_heading_size(
    text: str,
    box_w_in: float,
    box_h_in: float,
    base_pt: int,
    font: str = "Calibri",
    min_pt: int = 16,
    inset_x: float = INSET_X,
) -> int:
    """The largest size at or below `base_pt` at which a single heading
    fits its band. Used for the content slide's header (a long, model-
    written title used to wrap to three lines and spill past the band's
    accent strip) and the title slide's own title."""
    text_w = max(box_w_in - 2 * inset_x, 0.5)
    text_h = max(box_h_in - 2 * INSET_Y, 0.3)
    for size in range(int(base_pt), min_pt - 1, -1):
        lines = line_count(text, text_w, size, font, bold=True, safety=HEADING_SAFETY)
        if lines * size * LINE_HEIGHT / 72.0 <= text_h:
            return size
    return min_pt


def manifest() -> dict:
    """Everything `frontend/src/slideFit.ts` needs to reproduce these
    numbers exactly. Shipped with each generated presentation rather than
    duplicated as frontend constants, so a change here can't silently
    leave the editor previewing a layout the file no longer has."""
    return {
        "char_widths": CHAR_WIDTHS,
        "default_char_width": DEFAULT_CHAR_WIDTH,
        "family_scale": FAMILY_SCALE,
        "default_family_scale": DEFAULT_FAMILY_SCALE,
        "bold_scale": BOLD_SCALE,
        "safety": SAFETY,
        "heading_safety": HEADING_SAFETY,
        "line_height": LINE_HEIGHT,
        "inset_x": INSET_X,
        "inset_y": INSET_Y,
        "bullet_indent": BULLET_INDENT,
        "space_before_ratio": SPACE_BEFORE_RATIO,
    }
