"""Skill: PowerPoint presentation, rendered to a .pptx file.

Two generation paths, chosen by `GenerationContext.pipeline`:

  - multi-agent (default): the streamed call is an *architect* that plans
    the deck — titles, pedagogical roles, what each slide must cover —
    and then one agent per slide writes, reviews, annotates and
    illustrates that slide alone. See `services/deck_pipeline.py` and
    `services/slide_agents.py`.
  - single call (Settings -> Agenți -> off): the streamed call writes the
    whole Markdown deck itself and one batch subagent picks the diagrams.
    Several times faster and cheaper; noticeably blander, and nothing
    re-checks the maths.

Both end at the same place — a `{title, subtitle, slides}` outline handed
to `pptx_builder` — so everything downstream (the file, the editor's
preview, the autofit numbers, the diagrams) is identical between them.
"""

from ..errors import E_MARKDOWN_PARSE, HarnessError
from ..services import deck_pipeline, diagram_subagent, markdown_outline
from ..services import pptx_theme as theme_mod
from ..services.pptx_builder import build_presentation, fit_slide, layout_manifest
from ..services.prompts import grade_label
from ..services.python_sandbox import png_data_uri
from .base import EditResult, FinalizeResult, GenerationContext, Skill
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

# The same carrier, for the architect's plan. Same shape on the wire (one
# Markdown string) and the same parser, because the plan deliberately
# reuses the deck's own Markdown structure — only the description
# changes, and it changes for the same reason the tool call exists at all:
# a reasoning model told exactly what it is producing spirals less.
PLAN_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "trimite_plan",
        "description": "Trimite planul prezentării (titluri de slide-uri, roluri, ce acoperă fiecare).",
        "parameters": {
            "type": "object",
            "properties": {
                "markdown": {
                    "type": "string",
                    "description": (
                        "Planul în Markdown: titlu (# ...), subtitlu, și câte un slide (## ...) cu "
                        'liniile "rol:", ideile de acoperit, și "vizual:".'
                    ),
                }
            },
            "required": ["markdown"],
        },
    },
}


def _count_phrase(low: int, high: int) -> str:
    return str(low) if low == high else f"{low}-{high}"


def _single_call_prompt(ctx: GenerationContext) -> str:
    """The pre-agents prompt: write the entire deck in one pass.

    The deck house style (settings panel -> "Stilul prezentărilor", plus
    this subject's own overrides) owns how many slides/bullets to ask for
    and whether teacher notes are wanted at all, so the structure the
    model writes matches the structure the .pptx is rendered with instead
    of being overridden after the fact."""
    deck = ctx.deck
    slides = _count_phrase(deck["slides_min"], deck["slides_max"])
    bullets = _count_phrase(deck["bullets_min"], deck["bullets_max"])
    notes_line = (
        '- Fiecare slide are o linie cu "> " pentru notița profesorului.\n'
        if deck["include_notes"]
        else '- Nu scrie linii care încep cu "> " (notițele profesorului nu sunt folosite).\n'
    )
    notes_example = (
        "> <o propoziție pe care profesorul o poate spune cu voce tare>\n" if deck["include_notes"] else ""
    )
    return (
        f'Creează o prezentare PowerPoint educațională, bogată în conținut, despre "{ctx.topic}" '
        f'(materia "{ctx.subject.label}") pentru {grade_label(ctx.grade)}, cu {slides} slide-uri.\n\n'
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
        + notes_example +
        "\n## <titlul celui de-al doilea slide>\n"
        "- <...>\n\n"
        "Reguli obligatorii:\n"
        f"- Fiecare slide are {bullets} puncte (linii care încep cu \"- \").\n"
        + notes_line +
        "- Fiecare punct este o propoziție COMPLETĂ (nu o idee trunchiată de 3-4 cuvinte) care chiar explică ceva, "
        "nu doar îl numește — scrie cât ai nevoie ca să fie clar și interesant, fără să te limitezi artificial.\n"
        "- Propozițiile trebuie să fie corecte gramatical, clare și potrivite vârstei, cu termeni reali (nu inventați) "
        "din materia respectivă — fără cuvinte inventate, fără propoziții fără sens.\n"
        "- Când e potrivit, include exemple numerice concrete (ex: „7 + 5 = 12”).\n"
        "- Îngroașă (cu **...**) cel mai important termen sau număr din fiecare punct.\n"
        "- Nu folosi alt format Markdown (fără tabele, fără imagini, fără linkuri, fără liste numerotate)."
    )


def _prompt(ctx: GenerationContext) -> str:
    if ctx.pipeline:
        return deck_pipeline.plan_prompt(ctx.grade, ctx.subject, ctx.topic, ctx.deck)
    return _single_call_prompt(ctx)


async def _finalize(raw_text: str, ctx: GenerationContext) -> FinalizeResult:
    deck = ctx.deck

    if ctx.pipeline:
        try:
            result = await deck_pipeline.build_deck(
                raw_text,
                grade=ctx.grade,
                subject=ctx.subject,
                topic=ctx.topic,
                deck=deck,
                system_prompt=ctx.system_prompt,
                main_model=ctx.model,
                trace=ctx.trace,
            )
        except ValueError as exc:
            raise HarnessError(E_MARKDOWN_PARSE, detail=str(exc)) from exc
        outline, diagrams, report = result.outline, result.diagrams, result.report
    else:
        try:
            outline = markdown_outline.extract_outline(markdown_outline.extract_markdown(raw_text))
        except ValueError as exc:
            raise HarnessError(E_MARKDOWN_PARSE, detail=str(exc)) from exc
        # Best-effort: one batch subagent call + a sandboxed render per
        # chosen slide — never raises, so a failure here just means fewer
        # diagrams, not a failed presentation.
        diagrams = (
            await diagram_subagent.generate_diagrams(
                outline, subject=ctx.subject, main_model=ctx.model, deck=deck, trace=ctx.trace
            )
            if deck["include_diagrams"]
            else []
        )
        report = {"pipeline": "single", "slides": [], "diagram_count": sum(1 for d in diagrams if d)}

    pptx_bytes = build_presentation(outline, diagram_images=diagrams, deck=deck)

    # Surfaced to the frontend so its visual slide editor can render a
    # faithful preview (matching header/accent colors, and the same
    # diagrams) without re-implementing `pick_theme`'s keyword matching —
    # see services/pptx_theme.theme_colors_dict.
    slides = outline.get("slides", [])
    headings = " ".join(item.get("heading", "") for item in slides)
    resolved_theme = theme_mod.resolve_theme(
        outline.get("title", ""), outline.get("subtitle", ""), headings, deck=deck
    )
    theme = theme_mod.theme_colors_dict(
        outline.get("title", ""), outline.get("subtitle", ""), headings, deck=deck
    )
    diagram_uris = [png_data_uri(d) if d else None for d in diagrams]

    return FinalizeResult(
        ui_result={
            "kind": "presentation",
            "outline": outline,
            "diagrams": diagram_uris,
            "theme": theme,
            # What the agents did, per slide — shown in the editor so a
            # teacher can see which slides were corrected and why, instead
            # of having to diff the result against nothing.
            "agents": report,
            "subject": {"id": ctx.subject.id, "label": ctx.subject.label},
            # The full house style the file was built with — geometry in
            # inches, the text metrics behind the autofit, the fonts and
            # the structural toggles. The editor draws its canvas from
            # this rather than from CSS constants of its own, so what a
            # teacher edits is the layout the .pptx actually has.
            "layout": layout_manifest(deck, resolved_theme),
            # Pre-computed so the editor starts out agreeing with the
            # file even before the teacher types anything; it recomputes
            # from `layout.metrics` on every keystroke after that.
            # `diagram_uris` is empty, not None-padded, when diagrams are
            # turned off entirely — index defensively rather than assuming
            # it is one entry per slide.
            "fit": [
                fit_slide(item, deck, i < len(diagram_uris) and diagram_uris[i] is not None)
                for i, item in enumerate(slides)
            ],
        },
        save_bytes=pptx_bytes,
    )


def _apply_edit(payload: dict) -> EditResult:
    # Diagrams aren't regenerated here: apply_edit is synchronous (every
    # skill's is — see base.EditApplier), but the subagent calls are async.
    # A manually-edited-and-resaved deck is text-only; generate again from
    # scratch to get illustrated slides back.
    outline = payload.get("outline") or {}
    return EditResult(save_bytes=build_presentation(outline))


register(
    Skill(
        id="prezentare",
        label="Prezentare PPT",
        emoji="📊",
        description=(
            "Structură de prezentare PowerPoint, generată ca fișier .pptx. Cu agenții porniți, "
            "fiecare slide e scris, verificat și ilustrat de agentul lui "
            "(număr de slide-uri și stil vizual: Setări → Stilul prezentărilor)."
        ),
        kind="presentation",
        extension="pptx",
        temperature=0.6,
        max_tokens=10240,
        prompt_builder=_prompt,
        finalize=_finalize,
        apply_edit=_apply_edit,
        tool_schema=TOOL_SCHEMA,
        plan_tool_schema=PLAN_TOOL_SCHEMA,
    )
)
