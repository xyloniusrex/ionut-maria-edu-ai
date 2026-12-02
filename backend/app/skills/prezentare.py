"""Skill: PowerPoint presentation outline, rendered to a .pptx file."""

from ..errors import E_MARKDOWN_PARSE, HarnessError
from ..services import diagram_subagent, markdown_outline
from ..services import pptx_theme as theme_mod
from ..services.pptx_builder import build_presentation
from ..services.prompts import grade_label
from ..services.python_sandbox import png_data_uri
from .base import EditResult, FinalizeResult, Skill
from .registry import register

# A single free-text field, not one-per-slide structure: the model still
# writes the same Markdown the prompt asks for, just carried as a string
# argument. Forcing this tool call (for models verified tool-capable —
# see services/catalog.supports_tools) is what empirically keeps a
# reasoning model from spiraling indefinitely in hidden "thinking" instead
# of ever producing output (see the skill's max_tokens comment below);
# every other model falls back to the plain free-text path unchanged,
# where the raw response is just the Markdown document itself.
TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "trimite_prezentare",
        "description": "Trimite documentul Markdown al prezentării generate.",
        "parameters": {
            "type": "object",
            "properties": {
                "markdown": {
                    "type": "string",
                    "description": (
                        "Documentul Markdown complet: titlu (# ...), subtitlu, și "
                        "slide-uri (## ...) cu puncte (- ...) și notă (> ...)."
                    ),
                }
            },
            "required": ["markdown"],
        },
    },
}


def _prompt(grade: int, subject: str, topic: str) -> str:
    return (
        f'Creează o prezentare PowerPoint educațională, bogată în conținut, despre "{topic}" '
        f'(materia "{subject}") pentru {grade_label(grade)}, cu 5-7 slide-uri.\n\n'
        "Scrie STRICT în Markdown, fără alt text înainte sau după, respectând exact această structură. "
        "Tot ce e scris între < > mai jos este o INSTRUCȚIUNE despre ce să pui acolo, NU text de copiat — "
        "înlocuiește-l integral cu conținut real, specific subiectului:\n\n"
        "# <titlul prezentării, specific subiectului>\n"
        "<un subtitlu scurt și prietenos, specific subiectului>\n\n"
        "## <titlul primului slide, specific subiectului>\n"
        "- <idee explicată într-o propoziție completă, cu **un termen cheie îngroșat**>\n"
        "- <a doua idee, la fel de detaliată>\n"
        "- <a treia idee>\n"
        "- <a patra idee>\n"
        "> <o propoziție pe care profesorul o poate spune cu voce tare>\n\n"
        "## <titlul celui de-al doilea slide>\n"
        "- <...>\n\n"
        "Reguli obligatorii:\n"
        "- Fiecare slide are 4-5 puncte (linii care încep cu \"- \"), și o linie cu \"> \" pentru notița profesorului.\n"
        "- Fiecare punct este o propoziție COMPLETĂ (nu o idee trunchiată de 3-4 cuvinte) care chiar explică ceva, "
        "nu doar îl numește — scrie cât ai nevoie ca să fie clar și interesant, fără să te limitezi artificial.\n"
        "- Propozițiile trebuie să fie corecte gramatical, clare și potrivite vârstei, cu termeni reali (nu inventați) "
        "din materia respectivă — fără cuvinte inventate, fără propoziții fără sens.\n"
        "- Când e potrivit, include exemple numerice concrete (ex: „7 + 5 = 12”).\n"
        "- Îngroașă (cu **...**) cel mai important termen sau număr din fiecare punct.\n"
        "- Nu folosi alt format Markdown (fără tabele, fără imagini, fără linkuri, fără liste numerotate)."
    )


async def _finalize(raw_text: str) -> FinalizeResult:
    try:
        outline = markdown_outline.extract_outline(markdown_outline.extract_markdown(raw_text))
    except ValueError as exc:
        raise HarnessError(E_MARKDOWN_PARSE, detail=str(exc)) from exc
    # Best-effort: a subagent call + sandboxed render per candidate slide,
    # picking real content-driven diagrams (bar chart / process / parts) —
    # never raises, so a failure here just means fewer diagrams, not a
    # failed presentation (see diagram_subagent.generate_diagrams).
    diagrams = await diagram_subagent.generate_diagrams(outline)
    pptx_bytes = build_presentation(outline, diagram_images=diagrams)

    # Surfaced to the frontend so its visual slide editor can render a
    # faithful preview (matching header/accent colors, and the same
    # diagrams) without re-implementing `pick_theme`'s keyword matching —
    # see services/pptx_theme.theme_colors_dict.
    slides = outline.get("slides", [])
    headings = " ".join(item.get("heading", "") for item in slides)
    theme = theme_mod.theme_colors_dict(outline.get("title", ""), outline.get("subtitle", ""), headings)
    diagram_uris = [png_data_uri(d) if d else None for d in diagrams]

    return FinalizeResult(
        ui_result={"kind": "presentation", "outline": outline, "diagrams": diagram_uris, "theme": theme},
        save_bytes=pptx_bytes,
    )


def _apply_edit(payload: dict) -> EditResult:
    # Diagrams aren't regenerated here: apply_edit is synchronous (every
    # skill's is — see base.EditApplier), but the subagent call is async.
    # A manually-edited-and-resaved deck is text-only; generate again from
    # scratch to get illustrated slides back.
    outline = payload.get("outline") or {}
    return EditResult(save_bytes=build_presentation(outline))


register(
    Skill(
        id="prezentare",
        label="Prezentare PPT",
        emoji="📊",
        description="Structură de prezentare PowerPoint, 5-7 slide-uri, generată ca fișier .pptx.",
        kind="presentation",
        extension="pptx",
        temperature=0.6,
        max_tokens=10240,
        prompt_builder=_prompt,
        finalize=_finalize,
        apply_edit=_apply_edit,
        tool_schema=TOOL_SCHEMA,
    )
)
