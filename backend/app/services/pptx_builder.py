import io

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

TITLE_BG = RGBColor(0x3F, 0x37, 0xC9)
ACCENT = RGBColor(0xFF, 0xB8, 0x00)
TEXT_DARK = RGBColor(0x1A, 0x1A, 0x2E)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def _set_background(slide, color: RGBColor) -> None:
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = color


def build_presentation(outline: dict) -> bytes:
    """Build a kid-friendly .pptx file from a structured outline and return raw bytes."""
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    title = outline.get("title", "Prezentare")
    subtitle = outline.get("subtitle", "")

    # Title slide
    slide = prs.slides.add_slide(blank_layout)
    _set_background(slide, TITLE_BG)

    title_box = slide.shapes.add_textbox(Inches(1), Inches(2.5), Inches(11.3), Inches(1.8))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.size = Pt(48)
    p.font.bold = True
    p.font.color.rgb = WHITE

    if subtitle:
        sub_box = slide.shapes.add_textbox(Inches(1), Inches(4.3), Inches(11.3), Inches(1.2))
        tf2 = sub_box.text_frame
        tf2.word_wrap = True
        p2 = tf2.paragraphs[0]
        p2.text = subtitle
        p2.font.size = Pt(24)
        p2.font.color.rgb = ACCENT

    # Content slides
    for item in outline.get("slides", []):
        slide = prs.slides.add_slide(blank_layout)
        _set_background(slide, WHITE)

        # colored accent bar
        bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(1.0))
        bar.fill.solid()
        bar.fill.fore_color.rgb = ACCENT
        bar.line.fill.background()

        heading_box = slide.shapes.add_textbox(Inches(0.6), Inches(0.12), Inches(12), Inches(0.8))
        htf = heading_box.text_frame
        hp = htf.paragraphs[0]
        hp.text = item.get("heading", "")
        hp.font.size = Pt(32)
        hp.font.bold = True
        hp.font.color.rgb = TEXT_DARK

        body_box = slide.shapes.add_textbox(Inches(0.8), Inches(1.5), Inches(11.5), Inches(5.3))
        btf = body_box.text_frame
        btf.word_wrap = True
        bullets = item.get("bullets", [])
        for i, bullet in enumerate(bullets):
            bp = btf.paragraphs[0] if i == 0 else btf.add_paragraph()
            bp.text = f"• {bullet}"
            bp.font.size = Pt(26)
            bp.font.color.rgb = TEXT_DARK
            bp.space_after = Pt(14)

        notes = item.get("notes")
        if notes:
            slide.notes_slide.notes_text_frame.text = notes

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
