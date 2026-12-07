"""Renders a structured outline (title/subtitle/slides) into a styled
.pptx built on real PowerPoint placeholders (Title Slide / Title and
Content layouts), not free-floating textboxes — so the result behaves
like a normal deck in PowerPoint: Outline view shows real titles, bullet
lists use native formatting, and every piece of text is click-to-edit in
the layout's own placeholder. Decorative color/illustration (see
`pptx_theme`) sits entirely in the slide background and a handful of
small accent shapes that never overlap the placeholders' editable text.
The outline shape itself is unchanged, so the frontend editor and the
model's Markdown contract both need no changes here.
"""

import io
from contextvars import ContextVar
from typing import List, Optional

from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

from . import markdown_outline
from . import pptx_theme as theme_mod
from . import python_sandbox
from . import settings_store
from . import signature
from . import text_fit

SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5
SLIDE_W = Inches(SLIDE_W_IN)
SLIDE_H = Inches(SLIDE_H_IN)
WHITE = (255, 255, 255)

# The one piece of deck copy the harness writes itself rather than the
# model. Named so the editor can preview the same words.
CLOSING_TITLE = "Mulțumim!"

# Every piece of slide geometry, in inches, in one place — read by the
# drawing code below and shipped to the frontend by `layout_manifest()`,
# so the editor's canvas is the same rectangle arithmetic as the file
# instead of a hand-tuned CSS approximation that drifts from it.
LAYOUT = {
    "slide": {"w": SLIDE_W_IN, "h": SLIDE_H_IN},
    "cover": {
        "hero": {"w": 4.6},            # full-bleed panel down the right edge
        "seam": {"w_pt": 4.0},         # accent rule marking the panel's edge
        "chip": {"x": 0.9, "y": 0.9, "h": 0.55, "pad": 0.42, "size_pt": 13},
        "title": {"x": 0.9, "y": 1.6, "w": 7.6, "h": 2.55, "size_pt": 44},
        "rule": {"x": 0.95, "y": 4.35, "w": 1.6, "h_pt": 5.0},
        "subtitle": {"x": 0.9, "y": 4.6, "w": 7.6, "h": 1.6, "size_pt": 22},
        # Below the subtitle band and clear of the hero panel's left edge
        # (13.333 - 4.6 = 8.73"), so a long school name has room to wrap.
        "signature": {"x": 0.9, "y": 6.35, "w": 7.6, "h": 0.75, "size_pt": 13},
    },
    "content": {
        "header": {"h": 1.35, "size_pt": 28, "pad_x": 0.6, "pad_right": 1.2},
        "strip": {"h_pt": 5.0},
        "badge": {"size": 1.0, "y": 0.18, "right_gap": 0.1},
        "rail": {"x": 0.6, "y": 1.75, "w_pt": 5.0, "h": 5.0},
        "body": {"x": 0.95, "y": 1.8, "h": 5.0, "w_full": 11.7, "w_split": 5.8,
                 "space_after_pt": 14.0, "min_size_pt": 11},
        # Panel ratio (1.67) is deliberately close to what
        # `diagram_templates` actually renders (1.43-2.12), so a landscape
        # diagram fills it instead of floating in a tall empty box.
        "diagram": {"x": 7.05, "y": 2.55, "w": 5.85, "h": 3.5},
        "footer": {"dot": {"x": 0.5, "y": 7.18, "size": 0.12},
                   "number": {"x": 11.55, "y": 7.02, "w": 1.1, "h": 0.35, "size_pt": 11}},
        "blob": {"w": 2.6, "right": 2.2, "bottom": 1.4},
    },
    "closing": {
        "badge": {"size": 2.2, "y": 1.2},
        "title": {"x": 1.5, "y": 4.0, "w": 10.3, "h": 1.1, "size_pt": 40},
        "subtitle": {"x": 1.5, "y": 5.1, "w": 10.3, "h": 0.9, "size_pt": 18},
        "signature": {"x": 1.5, "y": 6.1, "w": 10.3, "h": 0.7, "size_pt": 13},
    },
}

# The deck house style in force for the build currently running (see
# settings_store.DECK_DEFAULTS). A ContextVar rather than a parameter
# threaded through every helper: the font and body size are read deep
# inside run-level helpers that have no other reason to know about
# settings, and a ContextVar keeps concurrent generations from reading
# each other's style the way a plain module global would.
_DECK: ContextVar[dict] = ContextVar("deck_style", default=settings_store.DECK_DEFAULTS)


def _deck() -> dict:
    return _DECK.get()


# The smallest rectangle a teacher can drag an element down to, in inches.
# Below this a box holds no readable line even at `min_size_pt`, and a
# zero-sized shape is one nobody can grab again to make bigger.
MIN_BOX_IN = 0.5


def box_override(raw, default: dict) -> dict:
    """One rectangle the teacher moved or resized in the editor, clamped
    onto the slide — `{x, y, w, h}` in inches, and only those four keys
    (`default` may be a LAYOUT entry carrying `size_pt` alongside them).

    Re-clamped here rather than trusted from the request. The editor's own
    drag handles already keep every box on the slide, but the editor also
    hands over the artifact's raw JSON for editing — by hand, and by the
    follow-up agent — and neither of those goes through a drag handle. A
    field that isn't a usable number falls back to the house-style default
    for it, which is what makes a partial override ("just move it left") a
    legal thing to write."""
    box = {key: float(default[key]) for key in ("x", "y", "w", "h")}
    if isinstance(raw, dict):
        for key in box:
            if key not in raw:
                continue
            try:
                box[key] = float(raw[key])
            except (TypeError, ValueError):
                continue
    box["w"] = max(MIN_BOX_IN, min(SLIDE_W_IN, box["w"]))
    box["h"] = max(MIN_BOX_IN, min(SLIDE_H_IN, box["h"]))
    box["x"] = max(0.0, min(SLIDE_W_IN - box["w"], box["x"]))
    box["y"] = max(0.0, min(SLIDE_H_IN - box["h"], box["y"]))
    return {key: round(value, 3) for key, value in box.items()}


def boxes_of(source: dict) -> dict:
    """The `boxes` map on an outline or one of its slides, or `{}`.

    Absent on everything the model produces: a generated deck uses the
    house-style geometry, and this only appears once a teacher has
    dragged something. That is why every read of it is defensive — most
    decks never have one."""
    boxes = source.get("boxes")
    return boxes if isinstance(boxes, dict) else {}


def _signature_block(slide, spec: dict, rgb, alignment) -> None:
    """The teacher's credit line, when one is configured (see
    `services/signature.py`).

    A plain textbox, not a placeholder: the Title Slide layout carries a
    Title and a Subtitle, and a signature is neither — routing it through
    one would make it show up in PowerPoint's Outline view as part of the
    deck's content, and would cost the subtitle its own box."""
    lines = signature.deck_lines()
    if not lines:
        return
    box = slide.shapes.add_textbox(
        Inches(spec["x"]), Inches(spec["y"]), Inches(spec["w"]), Inches(spec["h"])
    )
    frame = box.text_frame
    frame.word_wrap = True
    for i, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        paragraph.alignment = alignment
        # The school line is set a point smaller than the name line: it is
        # context, and reading as a second title competes with the real one.
        _set_run(paragraph.add_run(), line, spec["size_pt"] - (0 if i == 0 else 1), rgb)


def _font() -> str:
    return _deck().get("font") or settings_store.DECK_DEFAULTS["font"]


def _no_line(shape) -> None:
    shape.line.fill.background()


def _solid(shape, rgb) -> None:
    shape.fill.solid()
    shape.fill.fore_color.rgb = theme_mod.rgb_color(rgb)
    _no_line(shape)


def _gradient(shape, rgb_from, rgb_to, angle=45.0) -> None:
    shape.fill.gradient()
    stops = shape.fill.gradient_stops
    stops[0].color.rgb = theme_mod.rgb_color(rgb_from)
    stops[0].position = 0.0
    stops[1].color.rgb = theme_mod.rgb_color(rgb_to)
    stops[1].position = 1.0
    shape.fill.gradient_angle = angle
    _no_line(shape)


def _send_to_back(slide, shape) -> None:
    """Moves `shape` behind everything else on `slide`, placeholders
    included. Needed because a slide created from a layout already has
    its placeholders in the shape tree before we add anything — a
    decorative shape added afterward would otherwise render on top of,
    and potentially obscure, editable placeholder text it happens to
    overlap."""
    sp_tree = slide.shapes._spTree
    sp_tree.remove(shape._element)
    sp_tree.insert(2, shape._element)


def _set_run(run, text, size, rgb, bold=False, italic=False):
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.name = _font()
    run.font.color.rgb = theme_mod.rgb_color(rgb)


def _rich_paragraph(paragraph, text, size, rgb, bold=False):
    """Adds one run per **bold**/*italic* segment of `text` — used for
    every piece of model-written free text (titles, headings, bullets),
    since any of it may carry inline markdown that needs to actually
    render as formatting instead of leaking literal asterisks."""
    for segment, seg_bold, seg_italic in markdown_outline.parse_inline(text):
        if segment:
            _set_run(paragraph.add_run(), segment, size, rgb, bold=bold or seg_bold, italic=seg_italic)


def _corner_blob(slide, left, top, size, rgb):
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, left, top, size, size)
    _solid(shape, rgb)
    shape.shadow.inherit = False
    _send_to_back(slide, shape)
    return shape


def _add_hero_picture(slide, theme):
    """The illustrated panel down the right edge of a cover slide.

    It used to be rendered in the same primary->shade(0.45) range as the
    slide's own background gradient, but the background's is a 120-degree
    diagonal and the panel's is vertical, so the two never lined up: the
    panel's left edge read as a rendering seam down the middle of the
    slide rather than as a design element. It is now deliberately darker
    than the background it meets, and the edge is marked with an accent
    rule — the same boundary, now obviously on purpose."""
    panel_w_in = LAYOUT["cover"]["hero"]["w"]
    panel_h_in = SLIDE_H_IN
    buf = theme_mod.render_hero(
        theme,
        width=int(panel_w_in * 130),
        height=int(panel_h_in * 130),
        top=theme_mod.shade(theme.primary, 0.2),
        bottom=theme_mod.shade(theme.primary, 0.62),
    )
    left = SLIDE_W - Inches(panel_w_in)
    pic = slide.shapes.add_picture(buf, left, 0, Inches(panel_w_in), Inches(panel_h_in))
    _send_to_back(slide, pic)

    seam = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, 0, Pt(LAYOUT["cover"]["seam"]["w_pt"]), SLIDE_H)
    _solid(seam, theme.accent)
    seam.shadow.inherit = False
    return pic


def _add_badge_picture(slide, theme, left, top, size):
    buf = theme_mod.render_badge(theme, size=256)
    return slide.shapes.add_picture(buf, left, top, size, size)


def _add_diagram_picture(slide, png_bytes, left, top, width, height):
    """Places a diagram PNG (from `diagram_subagent`) scaled to fit inside
    `width`x`height` without distortion, centered in that box — the
    source image's own aspect ratio rarely matches the panel exactly."""
    img = io.BytesIO(png_bytes)
    with Image.open(img) as pic:
        src_w, src_h = pic.size
    img.seek(0)

    box_ratio = width / height
    src_ratio = src_w / src_h
    if src_ratio > box_ratio:
        draw_w, draw_h = width, width / src_ratio
    else:
        draw_w, draw_h = height * src_ratio, height
    left = left + (width - draw_w) / 2
    top = top + (height - draw_h) / 2
    slide.shapes.add_picture(img, left, top, int(draw_w), int(draw_h))


def _cover_slide(prs, bg_from, bg_to, bg_angle):
    """Shared setup for the title and closing slides: both are built on
    the "Title Slide" layout (real Title + Subtitle placeholders) over a
    gradient background, decorated with corner blobs sent behind
    everything."""
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    bg = slide.background
    bg.fill.gradient()
    stops = bg.fill.gradient_stops
    stops[0].color.rgb = theme_mod.rgb_color(bg_from)
    stops[0].position = 0.0
    stops[1].color.rgb = theme_mod.rgb_color(bg_to)
    stops[1].position = 1.0
    bg.fill.gradient_angle = bg_angle
    return slide


def cover_chip_width_in(label: str) -> float:
    """How wide the subject chip has to be to hold `label`. It used to be
    a flat 2.6", which left "ȘTIINȚE" marooned in the middle of an
    oversized pill and (with `word_wrap` off) let a longer label such as
    "EDUCAȚIE FIZICĂ" draw straight out past the pill's rounded end."""
    cover = LAYOUT["cover"]["chip"]
    text_in = text_fit.text_width_em(label.upper(), _font(), bold=True) * cover["size_pt"] / 72.0
    return max(1.5, round(text_in + 2 * cover["pad"], 2))


def _title_slide(prs, outline: dict, theme) -> None:
    cover = LAYOUT["cover"]
    slide = _cover_slide(prs, theme.primary, theme_mod.shade(theme.primary, 0.5), 120.0)

    # The small blob sits above and left of the big one rather than
    # inside it: at its old (-0.6, 6.4) / 1.8" it was entirely contained
    # by the 3.2" blob drawn in front of it, so it never rendered at all.
    _corner_blob(slide, Inches(-1.4), Inches(5.6), Inches(3.2), theme_mod.tint(theme.primary, 0.12))
    _corner_blob(slide, Inches(1.1), Inches(6.5), Inches(1.1), theme_mod.tint(theme.primary, 0.06))
    _add_hero_picture(slide, theme)

    # Where the two text boxes actually are: the house-style rectangle,
    # unless this deck was rearranged in the editor.
    boxes = boxes_of(outline)
    title_box = box_override(boxes.get("title"), cover["title"])
    subtitle_box = box_override(boxes.get("subtitle"), cover["subtitle"])

    if theme.motif != "general":
        chip_w = cover_chip_width_in(theme.label)
        chip = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            Inches(cover["chip"]["x"]), Inches(cover["chip"]["y"]),
            Inches(chip_w), Inches(cover["chip"]["h"]),
        )
        _solid(chip, theme.accent)
        chip.adjustments[0] = 0.5
        chip.shadow.inherit = False
        ctf = chip.text_frame
        ctf.word_wrap = False
        ctf.margin_top = 0
        ctf.margin_bottom = 0
        cp = ctf.paragraphs[0]
        cp.alignment = PP_ALIGN.CENTER
        _set_run(cp.add_run(), theme.label.upper(), cover["chip"]["size_pt"],
                 theme_mod.shade(theme.accent, 0.55), bold=True)

    title = outline.get("title", "Prezentare")
    title_pt = text_fit.fit_heading_size(
        markdown_outline.plain_text(title), title_box["w"], title_box["h"],
        cover["title"]["size_pt"], _font(), min_pt=26,
    )
    title_ph = slide.placeholders[0]
    title_ph.left, title_ph.top, title_ph.width, title_ph.height = (
        Inches(title_box["x"]), Inches(title_box["y"]), Inches(title_box["w"]), Inches(title_box["h"])
    )
    title_tf = title_ph.text_frame
    title_tf.word_wrap = True
    title_tf.vertical_anchor = MSO_ANCHOR.BOTTOM
    tp = title_tf.paragraphs[0]
    tp.alignment = PP_ALIGN.LEFT
    _rich_paragraph(tp, title, title_pt, WHITE, bold=True)

    rule = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(cover["rule"]["x"]), Inches(cover["rule"]["y"]),
        Inches(cover["rule"]["w"]), Pt(cover["rule"]["h_pt"]),
    )
    _solid(rule, theme.accent)
    rule.shadow.inherit = False

    subtitle = outline.get("subtitle", "")
    sub_pt = text_fit.fit_heading_size(
        markdown_outline.plain_text(subtitle), subtitle_box["w"], subtitle_box["h"],
        cover["subtitle"]["size_pt"], _font(), min_pt=14,
    )
    subtitle_ph = slide.placeholders[1]
    subtitle_ph.left, subtitle_ph.top, subtitle_ph.width, subtitle_ph.height = (
        Inches(subtitle_box["x"]),
        Inches(subtitle_box["y"]),
        Inches(subtitle_box["w"]),
        Inches(subtitle_box["h"]),
    )
    sub_tf = subtitle_ph.text_frame
    sub_tf.word_wrap = True
    sp = sub_tf.paragraphs[0]
    sp.alignment = PP_ALIGN.LEFT
    _rich_paragraph(sp, subtitle, sub_pt, theme_mod.tint(theme.accent, 0.3))

    _signature_block(
        slide, cover["signature"], theme_mod.tint(theme.primary, 0.78), PP_ALIGN.LEFT
    )


def _footer(slide, theme, index, total):
    footer = LAYOUT["content"]["footer"]
    if _deck()["show_slide_numbers"]:
        num = footer["number"]
        label = slide.shapes.add_textbox(
            Inches(num["x"]), Inches(num["y"]), Inches(num["w"]), Inches(num["h"])
        )
        label.text_frame.word_wrap = False
        p = label.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT
        # Darker than before (tint 0.15, not 0.4): the number sits on top
        # of the pale corner blob, where a light grey all but vanished.
        _set_run(p.add_run(), f"{index} / {total}", num["size_pt"], theme_mod.tint(theme.dark, 0.15))

    dot_spec = footer["dot"]
    dot = slide.shapes.add_shape(
        MSO_SHAPE.OVAL, Inches(dot_spec["x"]), Inches(dot_spec["y"]),
        Inches(dot_spec["size"]), Inches(dot_spec["size"]),
    )
    _solid(dot, theme.accent)
    dot.shadow.inherit = False


def content_body_box(has_diagram: bool, override=None) -> dict:
    """The body placeholder's rectangle, in inches — the one piece of
    content-slide geometry that depends on whether the slide got a
    diagram. Shared with `fit_slide` so the size the editor previews and
    the size written into the file are computed from the same box.

    `override` is this slide's own `boxes["body"]`, present only once the
    teacher has dragged it. It replaces the house-style rectangle rather
    than adjusting it, and the autofit runs against whatever comes out —
    so dragging a box narrower immediately shrinks the text that has to
    fit inside it, in the editor and in the file alike."""
    body = LAYOUT["content"]["body"]
    default = {
        "x": body["x"],
        "y": body["y"],
        "w": body["w_split"] if has_diagram else body["w_full"],
        "h": body["h"],
    }
    return box_override(override, default)


def fit_slide(item: dict, deck: dict, has_diagram: bool) -> dict:
    """How one content slide's text actually has to be set to fit: the
    heading size, the body size, the paragraph gap, and whether even the
    minimum size overflows.

    This is the whole reason `text_fit` exists — the sizes are written
    into the .pptx as real run sizes instead of being left to a
    `<a:normAutofit/>` PowerPoint only recomputes once someone edits the
    text. `prezentare` ships the same numbers to the editor so its
    preview shows the shrunk text the file will actually contain."""
    content = LAYOUT["content"]
    font = deck.get("font") or settings_store.DECK_DEFAULTS["font"]
    header = content["header"]
    box = content_body_box(has_diagram, boxes_of(item).get("body"))
    bullets = [markdown_outline.plain_text(b) for b in item.get("bullets", [])]

    heading_pt = text_fit.fit_heading_size(
        markdown_outline.plain_text(item.get("heading", "")),
        SLIDE_W_IN - header["pad_x"] - header["pad_right"],
        header["h"], header["size_pt"], font, min_pt=18, inset_x=0.0,
    )
    body_pt, gap_pt, overflows = text_fit.fit_body_size(
        bullets, box["w"], box["h"], int(deck["body_font_size"]), font,
        space_after_pt=content["body"]["space_after_pt"],
        min_pt=content["body"]["min_size_pt"],
    )
    return {
        "heading_pt": heading_pt,
        "body_pt": body_pt,
        "space_after_pt": gap_pt,
        "overflows": overflows,
        "box": box,
    }


def _content_slide(prs, item: dict, theme, index: int, total: int, diagram_png: Optional[bytes] = None) -> None:
    content = LAYOUT["content"]
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = theme_mod.rgb_color(WHITE)

    blob = content["blob"]
    _corner_blob(
        slide, SLIDE_W - Inches(blob["right"]), SLIDE_H - Inches(blob["bottom"]),
        Inches(blob["w"]), theme_mod.tint(theme.primary, 0.93),
    )

    fit = fit_slide(item, _deck(), diagram_png is not None)

    # The title placeholder IS the header band: resizing it full-width and
    # giving it its own gradient fill keeps the colored-banner look while
    # the title text stays a real, click-to-edit Title placeholder.
    header = content["header"]
    title_ph = slide.placeholders[0]
    title_ph.left, title_ph.top, title_ph.width, title_ph.height = 0, 0, SLIDE_W, Inches(header["h"])
    _gradient(title_ph, theme.primary, theme_mod.shade(theme.primary, 0.3), angle=0.0)
    title_tf = title_ph.text_frame
    title_tf.word_wrap = True
    title_tf.margin_left = Inches(header["pad_x"])
    title_tf.margin_right = Inches(header["pad_right"])
    title_tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    hp = title_tf.paragraphs[0]
    _rich_paragraph(hp, item.get("heading", ""), fit["heading_pt"], WHITE, bold=True)

    strip = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, 0, Inches(header["h"]), SLIDE_W, Pt(content["strip"]["h_pt"])
    )
    _solid(strip, theme.accent)
    strip.shadow.inherit = False

    badge = content["badge"]
    _add_badge_picture(
        slide, theme, SLIDE_W - Inches(badge["size"] + badge["right_gap"]),
        Inches(badge["y"]), Inches(badge["size"]),
    )

    rail_spec = content["rail"]
    rail = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(rail_spec["x"]), Inches(rail_spec["y"]),
        Pt(rail_spec["w_pt"]), Inches(rail_spec["h"]),
    )
    _solid(rail, theme.accent)
    rail.shadow.inherit = False

    box = fit["box"]
    body_ph = slide.placeholders[1]
    body_ph.left, body_ph.top, body_ph.width, body_ph.height = (
        Inches(box["x"]), Inches(box["y"]), Inches(box["w"]), Inches(box["h"])
    )
    body_tf = body_ph.text_frame
    body_tf.word_wrap = True
    # Explicit run sizes (from `fit_slide`) are what actually makes the
    # text fit; autofit stays on only as a safety net for the cases the
    # estimate gets wrong, since PowerPoint will recompute it the moment
    # a teacher edits the text.
    body_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    for i, bullet in enumerate(item.get("bullets", [])):
        p = body_tf.paragraphs[0] if i == 0 else body_tf.add_paragraph()
        p.space_after = Pt(fit["space_after_pt"])
        _rich_paragraph(p, bullet, fit["body_pt"], theme.dark)

    if diagram_png:
        diagram = box_override(boxes_of(item).get("diagram"), content["diagram"])
        _add_diagram_picture(
            slide, diagram_png, Inches(diagram["x"]), Inches(diagram["y"]),
            Inches(diagram["w"]), Inches(diagram["h"]),
        )

    _footer(slide, theme, index, total)

    notes = item.get("notes")
    if notes and _deck()["include_notes"]:
        slide.notes_slide.notes_text_frame.text = notes


def _closing_slide(prs, outline: dict, theme) -> None:
    slide = _cover_slide(prs, theme_mod.shade(theme.primary, 0.5), theme.primary, 300.0)
    _corner_blob(slide, Inches(10.6), Inches(-1.2), Inches(3.4), theme_mod.tint(theme.primary, 0.12))

    closing = LAYOUT["closing"]
    badge_size = Inches(closing["badge"]["size"])
    _add_badge_picture(slide, theme, int((SLIDE_W - badge_size) / 2), Inches(closing["badge"]["y"]), badge_size)

    title_ph = slide.placeholders[0]
    title_ph.left, title_ph.top, title_ph.width, title_ph.height = (
        Inches(closing["title"]["x"]), Inches(closing["title"]["y"]),
        Inches(closing["title"]["w"]), Inches(closing["title"]["h"]),
    )
    tp = title_ph.text_frame.paragraphs[0]
    tp.alignment = PP_ALIGN.CENTER
    _set_run(tp.add_run(), CLOSING_TITLE, closing["title"]["size_pt"], WHITE, bold=True)

    subtitle = outline.get("subtitle", "")
    sub_pt = text_fit.fit_heading_size(
        markdown_outline.plain_text(subtitle), closing["subtitle"]["w"], closing["subtitle"]["h"],
        closing["subtitle"]["size_pt"], _font(), min_pt=12,
    )
    subtitle_ph = slide.placeholders[1]
    subtitle_ph.left, subtitle_ph.top, subtitle_ph.width, subtitle_ph.height = (
        Inches(closing["subtitle"]["x"]),
        Inches(closing["subtitle"]["y"]),
        Inches(closing["subtitle"]["w"]),
        Inches(closing["subtitle"]["h"]),
    )
    sub_tf = subtitle_ph.text_frame
    sub_tf.word_wrap = True
    sp = sub_tf.paragraphs[0]
    sp.alignment = PP_ALIGN.CENTER
    _rich_paragraph(sp, subtitle, sub_pt, theme_mod.tint(theme.accent, 0.2))

    _signature_block(
        slide, closing["signature"], theme_mod.tint(theme.primary, 0.78), PP_ALIGN.CENTER
    )


def build_presentation(
    outline: dict,
    diagram_images: Optional[List[Optional[bytes]]] = None,
    deck: Optional[dict] = None,
) -> bytes:
    """Build a themed .pptx file from a structured outline, built on real
    PowerPoint placeholders throughout, and return raw bytes. `diagram_images`,
    when given, is one optional PNG (from `diagram_subagent.generate_diagrams`)
    per slide in `outline["slides"]` — a slide with no diagram just gets the
    full-width text layout.

    `deck` is the house style to render with (see
    `settings_store.get_deck_settings`); left out, the saved settings are
    read here, so every call site gets the teacher's defaults without
    having to know they exist."""
    deck = settings_store.get_deck_settings() if deck is None else deck
    token = _DECK.set(deck)
    try:
        return _build(outline, diagram_images, deck)
    finally:
        _DECK.reset(token)


def _build(outline: dict, diagram_images, deck: dict) -> bytes:
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    title = outline.get("title", "")
    subtitle = outline.get("subtitle", "")
    slide_items = outline.get("slides", [])
    headings = " ".join(item.get("heading", "") for item in slide_items)
    theme = theme_mod.resolve_theme(title, subtitle, headings, deck=deck)

    _title_slide(prs, outline, theme)

    total = len(slide_items)
    for i, item in enumerate(slide_items, start=1):
        diagram_png = diagram_images[i - 1] if diagram_images and i - 1 < len(diagram_images) else None
        if not deck["include_diagrams"]:
            diagram_png = None
        _content_slide(prs, item, theme, i, total, diagram_png=diagram_png)

    if deck["include_closing_slide"]:
        _closing_slide(prs, outline, theme)

    # PowerPoint's own Author/Title fields, which is where Windows'
    # file properties and every "who made this?" dialog look — the
    # signature on the cover is for the people in the room, this is for
    # the file itself.
    author = signature.display_name()
    if author:
        prs.core_properties.author = author
        prs.core_properties.last_modified_by = author
    if title:
        prs.core_properties.title = markdown_outline.plain_text(title)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _preview_images(theme) -> dict:
    """The two theme pictures the .pptx embeds (`render_hero`'s cover
    panel and `render_badge`'s corner badge), as data URIs for the
    editor's canvas.

    Shipping the real images rather than approximating them in CSS is
    what lets the preview be honest: both are PIL-drawn flat-icon
    silhouettes with per-motif geometry, and no stylesheet was ever going
    to reproduce nine of those. Rendered small (a preview canvas is
    ~760px wide at most) so the two together add tens of kilobytes to the
    result, not hundreds."""
    cover = LAYOUT["cover"]["hero"]["w"]
    hero = theme_mod.render_hero(
        theme,
        width=int(cover * 70),
        height=int(SLIDE_H_IN * 70),
        top=theme_mod.shade(theme.primary, 0.2),
        bottom=theme_mod.shade(theme.primary, 0.62),
    )
    badge = theme_mod.render_badge(theme, size=96)
    return {
        "hero": python_sandbox.png_data_uri(hero.getvalue()),
        "badge": python_sandbox.png_data_uri(badge.getvalue()),
    }


def layout_manifest(deck: dict, theme=None) -> dict:
    """Everything the frontend slide editor needs to draw a canvas that
    matches the file: the geometry in inches, the text metrics behind
    `fit_slide`, and the house-style values (font, base body size,
    standard slides) the geometry is applied with.

    Shipped with each generated presentation rather than hardcoded in
    CSS — the editor's canvas used to be a hand-tuned approximation in
    percentages and `vw` units, which meant its proportions tracked the
    browser window instead of the slide, and drifted from the builder
    every time a number here changed."""
    return {
        "geometry": LAYOUT,
        "metrics": text_fit.manifest(),
        "images": _preview_images(theme) if theme is not None else None,
        "font": deck.get("font") or settings_store.DECK_DEFAULTS["font"],
        "body_font_size": int(deck["body_font_size"]),
        "closing_title": CLOSING_TITLE,
        "include_closing_slide": bool(deck["include_closing_slide"]),
        "include_notes": bool(deck["include_notes"]),
        "show_slide_numbers": bool(deck["show_slide_numbers"]),
        "bullets_min": int(deck["bullets_min"]),
        "bullets_max": int(deck["bullets_max"]),
        "slides_min": int(deck["slides_min"]),
        "slides_max": int(deck["slides_max"]),
        # The credit line as it will actually be written (empty when no
        # name is configured, or when decks are unsigned), so the editor's
        # canvas shows it instead of the teacher finding out from the file.
        "signature": signature.deck_lines(),
        # The drag handles' own floor, so the editor cannot let a box be
        # dragged to a size `box_override` would then clamp back.
        "min_box_in": MIN_BOX_IN,
    }
