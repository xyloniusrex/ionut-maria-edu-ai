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
from typing import List, Optional

from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

from . import markdown_outline
from . import pptx_theme as theme_mod

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
WHITE = (255, 255, 255)

FONT = "Calibri"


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
    run.font.name = FONT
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
    panel_w_in, panel_h_in = 4.6, 7.5
    buf = theme_mod.render_hero(theme, width=int(panel_w_in * 130), height=int(panel_h_in * 130))
    pic = slide.shapes.add_picture(buf, SLIDE_W - Inches(panel_w_in), 0, Inches(panel_w_in), Inches(panel_h_in))
    _send_to_back(slide, pic)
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
    slide.shapes.add_picture(img, left, top, draw_w, draw_h)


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


def _title_slide(prs, outline: dict, theme) -> None:
    slide = _cover_slide(prs, theme.primary, theme_mod.shade(theme.primary, 0.5), 120.0)

    _corner_blob(slide, Inches(-1.4), Inches(5.6), Inches(3.2), theme_mod.tint(theme.primary, 0.12))
    _corner_blob(slide, Inches(-0.6), Inches(6.4), Inches(1.8), theme_mod.shade(theme.primary, 0.15))
    _add_hero_picture(slide, theme)

    text_width = Inches(7.6)

    if theme.motif != "general":
        chip = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.9), Inches(0.9), Inches(2.6), Inches(0.55))
        _solid(chip, theme.accent)
        chip.adjustments[0] = 0.5
        chip.shadow.inherit = False
        ctf = chip.text_frame
        ctf.word_wrap = False
        ctf.margin_top = 0
        ctf.margin_bottom = 0
        cp = ctf.paragraphs[0]
        cp.alignment = PP_ALIGN.CENTER
        _set_run(cp.add_run(), theme.label.upper(), 13, theme_mod.shade(theme.accent, 0.55), bold=True)

    title_ph = slide.placeholders[0]
    title_ph.left, title_ph.top, title_ph.width, title_ph.height = Inches(0.9), Inches(1.75), text_width, Inches(2.6)
    title_tf = title_ph.text_frame
    title_tf.word_wrap = True
    tp = title_tf.paragraphs[0]
    tp.alignment = PP_ALIGN.LEFT
    _rich_paragraph(tp, outline.get("title", "Prezentare"), 44, WHITE, bold=True)

    rule = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.95), Inches(4.35), Inches(1.6), Pt(5))
    _solid(rule, theme.accent)
    rule.shadow.inherit = False

    subtitle = outline.get("subtitle", "")
    subtitle_ph = slide.placeholders[1]
    subtitle_ph.left, subtitle_ph.top, subtitle_ph.width, subtitle_ph.height = (
        Inches(0.9),
        Inches(4.6),
        text_width,
        Inches(1.6),
    )
    sub_tf = subtitle_ph.text_frame
    sub_tf.word_wrap = True
    sp = sub_tf.paragraphs[0]
    sp.alignment = PP_ALIGN.LEFT
    _rich_paragraph(sp, subtitle, 22, theme_mod.tint(theme.accent, 0.3))


def _footer(slide, theme, index, total):
    label = slide.shapes.add_textbox(Inches(11.9), Inches(7.08), Inches(1.2), Inches(0.35))
    p = label.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    _set_run(p.add_run(), f"{index} / {total}", 11, theme_mod.tint(theme.dark, 0.4))

    dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.5), Inches(7.18), Inches(0.12), Inches(0.12))
    _solid(dot, theme.accent)
    dot.shadow.inherit = False


def _content_slide(prs, item: dict, theme, index: int, total: int, diagram_png: Optional[bytes] = None) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = theme_mod.rgb_color(WHITE)

    _corner_blob(slide, SLIDE_W - Inches(2.2), SLIDE_H - Inches(1.4), Inches(2.6), theme_mod.tint(theme.primary, 0.93))

    # The title placeholder IS the header band: resizing it full-width and
    # giving it its own gradient fill keeps the colored-banner look while
    # the title text stays a real, click-to-edit Title placeholder.
    title_ph = slide.placeholders[0]
    title_ph.left, title_ph.top, title_ph.width, title_ph.height = 0, 0, SLIDE_W, Inches(1.35)
    _gradient(title_ph, theme.primary, theme_mod.shade(theme.primary, 0.3), angle=0.0)
    title_tf = title_ph.text_frame
    title_tf.word_wrap = True
    title_tf.margin_left = Inches(0.6)
    title_tf.margin_right = Inches(1.2)
    hp = title_tf.paragraphs[0]
    _rich_paragraph(hp, item.get("heading", ""), 28, WHITE, bold=True)

    strip = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(1.35), SLIDE_W, Pt(5))
    _solid(strip, theme.accent)
    strip.shadow.inherit = False

    _add_badge_picture(slide, theme, SLIDE_W - Inches(1.1), Inches(0.18), Inches(1.0))

    rail = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(1.75), Pt(5), Inches(5.0))
    _solid(rail, theme.accent)
    rail.shadow.inherit = False

    # The diagram panel is deliberately wide and short, not square: every
    # diagram_templates.py template is drawn landscape (a row of steps, an
    # upright bar chart, a 2-column grid), and fitting a landscape image
    # into a taller box just wastes space around it instead of making the
    # diagram bigger.
    body_width = Inches(6.1) if diagram_png else Inches(11.7)

    body_ph = slide.placeholders[1]
    body_ph.left, body_ph.top, body_ph.width, body_ph.height = Inches(0.95), Inches(1.8), body_width, Inches(5.0)
    body_tf = body_ph.text_frame
    body_tf.word_wrap = True
    body_tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    bullets = item.get("bullets", [])
    for i, bullet in enumerate(bullets):
        p = body_tf.paragraphs[0] if i == 0 else body_tf.add_paragraph()
        p.space_after = Pt(14)
        _rich_paragraph(p, bullet, 19 if diagram_png else 20, theme.dark)

    if diagram_png:
        _add_diagram_picture(slide, diagram_png, Inches(7.3), Inches(2.3), Inches(5.4), Inches(3.9))

    _footer(slide, theme, index, total)

    notes = item.get("notes")
    if notes:
        slide.notes_slide.notes_text_frame.text = notes


def _closing_slide(prs, outline: dict, theme) -> None:
    slide = _cover_slide(prs, theme_mod.shade(theme.primary, 0.5), theme.primary, 300.0)
    _corner_blob(slide, Inches(10.6), Inches(-1.2), Inches(3.4), theme_mod.tint(theme.primary, 0.12))

    badge_size = Inches(2.2)
    _add_badge_picture(slide, theme, (SLIDE_W - badge_size) / 2, Inches(1.2), badge_size)

    title_ph = slide.placeholders[0]
    title_ph.left, title_ph.top, title_ph.width, title_ph.height = Inches(1.5), Inches(4.0), Inches(10.3), Inches(1.1)
    tp = title_ph.text_frame.paragraphs[0]
    tp.alignment = PP_ALIGN.CENTER
    _set_run(tp.add_run(), "Mulțumim!", 40, WHITE, bold=True)

    subtitle = outline.get("subtitle", "")
    subtitle_ph = slide.placeholders[1]
    subtitle_ph.left, subtitle_ph.top, subtitle_ph.width, subtitle_ph.height = (
        Inches(1.5),
        Inches(5.1),
        Inches(10.3),
        Inches(0.9),
    )
    sp = subtitle_ph.text_frame.paragraphs[0]
    sp.alignment = PP_ALIGN.CENTER
    _rich_paragraph(sp, subtitle, 18, theme_mod.tint(theme.accent, 0.2))


def build_presentation(outline: dict, diagram_images: Optional[List[Optional[bytes]]] = None) -> bytes:
    """Build a themed .pptx file from a structured outline, built on real
    PowerPoint placeholders throughout, and return raw bytes. `diagram_images`,
    when given, is one optional PNG (from `diagram_subagent.generate_diagrams`)
    per slide in `outline["slides"]` — a slide with no diagram just gets the
    full-width text layout."""
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    title = outline.get("title", "")
    subtitle = outline.get("subtitle", "")
    slide_items = outline.get("slides", [])
    headings = " ".join(item.get("heading", "") for item in slide_items)
    theme = theme_mod.pick_theme(title, subtitle, headings)

    _title_slide(prs, outline, theme)

    total = len(slide_items)
    for i, item in enumerate(slide_items, start=1):
        diagram_png = diagram_images[i - 1] if diagram_images and i - 1 < len(diagram_images) else None
        _content_slide(prs, item, theme, i, total, diagram_png=diagram_png)

    _closing_slide(prs, outline, theme)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
