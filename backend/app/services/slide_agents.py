"""One agent per slide, with its own subagents.

A deck used to be a single model call: one prompt, one Markdown document,
every slide written in the same breath. That is why decks drifted — the
model's attention is spread over seven slides at once, so slide five gets
three-word bullets, the maths example on slide two is never re-checked,
and the diagram decision for every slide is made in one batch call that
never sees the final text.

Here, the architect's plan (see `deck_pipeline.py`) is handed to one agent
per slide, and each agent runs its own small team on that slide alone:

    slide_writer    writes this slide's bullets, to the house style's
                    bullet count, from the brief and the deck context
    slide_reviewer  re-reads what was written and fixes what is wrong —
                    a miscalculated sum, a term above the grade, a
                    truncated sentence, the wrong number of bullets
    slide_notes     writes the teacher's spoken note for the slide
    slide_visual    decides whether *this* slide wants a picture, from
                    the final text, choosing only among the templates
                    the subject allows

The writer and reviewer run in sequence (there is nothing to review
before the text exists); notes and visual run in parallel after them,
since both depend on the final text and on nothing else. Slides run in
parallel with each other, bounded by one shared semaphore sized from
Settings — the limit exists for NVIDIA's per-minute rate limit, not for
the event loop.

Every subagent is independently optional and independently degradable: a
failed writer falls back to the architect's brief points, a failed
reviewer leaves the text as written, a failed visual means no picture.
The only way to get no slide at all is for the architect not to have
planned one.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import List, Optional

from . import agents, markdown_outline, visual_prompts
from .agents import AgentError
from .subjects import SLIDE_ROLE_LABELS, ResolvedSubject

logger = logging.getLogger(__name__)

_STRUCTURED_SYSTEM_SUFFIX = (
    "\n\nRăspunzi STRICT apelând funcția dată, cu valorile cerute, fără text în plus."
)

WRITER_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_slide",
        "description": "Trimite conținutul final al acestui slide.",
        "parameters": {
            "type": "object",
            "properties": {
                "heading": {"type": "string", "description": "Titlul slide-ului, scurt și specific."},
                "bullets": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Ideile slide-ului, fiecare o propoziție completă, cu **termenul cheie îngroșat**."
                    ),
                },
                "note": {
                    "type": "string",
                    "description": "Notița profesorului (doar dacă e cerută explicit în mesaj).",
                },
            },
            "required": ["heading", "bullets"],
        },
    },
}

REVIEWER_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_verificare",
        "description": "Trimite slide-ul corectat și lista scurtă a corecturilor făcute.",
        "parameters": {
            "type": "object",
            "properties": {
                "ok": {"type": "boolean", "description": "true dacă slide-ul era deja corect."},
                "heading": {"type": "string"},
                "bullets": {"type": "array", "items": {"type": "string"}},
                "fixes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ce ai corectat, pe scurt, în română (gol dacă nu ai schimbat nimic).",
                },
            },
            "required": ["ok", "bullets"],
        },
    },
}

NOTES_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_notita",
        "description": "Trimite notița profesorului pentru acest slide.",
        "parameters": {
            "type": "object",
            "properties": {"note": {"type": "string"}},
            "required": ["note"],
        },
    },
}


@dataclass(frozen=True)
class DeckContext:
    """Everything a slide agent needs that is the same for every slide."""

    grade: int
    topic: str
    subject: ResolvedSubject
    deck: dict
    # The assembled system prompt of this generation — base safety/pedagogy
    # prompt, subject rules, the teacher's style choices, their free-text
    # prompt and their saved memories. Passed down verbatim so every
    # subagent writes under exactly the same invariants as the main call
    # instead of re-deriving a weaker prompt of its own.
    system_prompt: str
    main_model: str
    title: str
    subtitle: str
    headings: List[str]
    colors: dict
    free_drawing: bool


@dataclass
class SlideBrief:
    index: int
    heading: str
    points: List[str] = field(default_factory=list)
    role: str = ""
    visual_hint: str = ""


@dataclass
class SlideOutcome:
    index: int
    heading: str
    bullets: List[str]
    notes: str = ""
    diagram: Optional[bytes] = None
    diagram_title: str = ""
    diagram_template: str = ""
    fixes: List[str] = field(default_factory=list)
    steps: List[dict] = field(default_factory=list)

    def slide(self) -> dict:
        """The `{heading, bullets, notes}` shape `pptx_builder` consumes."""
        return {"heading": self.heading, "bullets": list(self.bullets), "notes": self.notes}

    def report(self) -> dict:
        """What the UI shows under "ce au făcut agenții" for this slide."""
        return {
            "index": self.index,
            "heading": self.heading,
            "steps": self.steps,
            "fixes": self.fixes,
            "diagram": self.diagram_template or None,
        }


def _balance_emphasis(text: str) -> str:
    """Drops an unmatched "**" from a bullet.

    `markdown_outline.parse_inline` only strips *matched* pairs, so a stray
    marker survives into the .pptx as two literal asterisks mid-sentence.
    Measured on a real run: the reviewer subagent returned "Aburul** este
    invizibil…" while reporting that it had fixed the bolding. Both the
    writer and the reviewer go through here, so neither can leak one."""
    if text.count("**") % 2 == 0:
        return text
    index = text.rfind("**")
    return (text[:index] + text[index + 2 :]).strip() if index != -1 else text


def _as_lines(value, limit: int = 12) -> List[str]:
    """A model's "list of strings" field, defensively: it may arrive as a
    real list, as one newline-joined string, or as a list with blanks and
    stray bullet markers in it."""
    if isinstance(value, str):
        items = value.splitlines()
    elif isinstance(value, (list, tuple)):
        items = []
        for entry in value:
            if isinstance(entry, str):
                items.append(entry)
            elif isinstance(entry, dict):
                items.append(str(entry.get("text") or entry.get("bullet") or ""))
    else:
        return []
    cleaned = []
    for item in items:
        text = str(item).strip().lstrip("-*• ").strip()
        if text:
            cleaned.append(_balance_emphasis(text))
    return cleaned[:limit]


def _count_phrase(low: int, high: int) -> str:
    return str(low) if low == high else f"{low}-{high}"


def _deck_context_block(ctx: DeckContext, brief: SlideBrief) -> str:
    others = [
        f"  {i + 1}. {heading}" + (" ← slide-ul tău" if i == brief.index else "")
        for i, heading in enumerate(ctx.headings)
    ]
    return (
        f'Prezentarea se numește „{ctx.title}”'
        + (f" ({ctx.subtitle})" if ctx.subtitle else "")
        + f', este despre „{ctx.topic}” și are {len(ctx.headings)} slide-uri:\n'
        + "\n".join(others)
    )


def _writer_prompt(ctx: DeckContext, brief: SlideBrief, want_note: bool) -> str:
    deck = ctx.deck
    bullets = _count_phrase(int(deck["bullets_min"]), int(deck["bullets_max"]))
    role_line = ""
    if brief.role:
        role_line = (
            f"Rolul acestui slide în lecție: {SLIDE_ROLE_LABELS.get(brief.role, brief.role)}.\n"
        )
    points = "\n".join(f"- {point}" for point in brief.points) or "- (planul nu a dat detalii)"
    note_line = (
        '\n- Completează și "note": o propoziție pe care profesorul o poate spune cu voce tare '
        "sau o întrebare pentru clasă.\n"
        if want_note
        else '\n- Lasă "note" gol.\n'
    )
    return (
        f"{_deck_context_block(ctx, brief)}\n\n"
        f"Scrie DOAR slide-ul {brief.index + 1}, intitulat „{brief.heading}”.\n"
        f"{role_line}"
        f"Planul cere ca acest slide să acopere:\n{points}\n\n"
        "Reguli pentru acest slide:\n"
        f"- Exact {bullets} idei (puncte).\n"
        "- Fiecare idee este o propoziție COMPLETĂ care explică ceva, nu doar numește "
        "(nu „Ciclul apei”, ci „Apa din râuri se încălzește la soare și se ridică în aer ca abur”).\n"
        "- Îngroașă cu **...** cel mai important termen sau număr din fiecare idee.\n"
        "- Nu repeta ideile celorlalte slide-uri din listă și nu scrie o concluzie generală "
        "a prezentării (dacă nu e chiar rolul acestui slide).\n"
        "- Poți corecta titlul slide-ului dacă planul l-a formulat greșit, dar păstrează-i sensul.\n"
        "- Nu folosi alt format: fără tabele, fără linkuri, fără liste numerotate, fără emoji în text."
        f"{note_line}"
    )


def _reviewer_prompt(ctx: DeckContext, heading: str, bullets: List[str]) -> str:
    deck = ctx.deck
    count = _count_phrase(int(deck["bullets_min"]), int(deck["bullets_max"]))
    body = "\n".join(f"- {bullet}" for bullet in bullets)
    return (
        f"Verifică slide-ul de mai jos, scris pentru {ctx.subject.label}, și corectează-l unde e nevoie.\n\n"
        f"Titlu: {heading}\n{body}\n\n"
        "Caută, în această ordine de importanță:\n"
        "1. Greșeli de fapt sau de calcul (orice cifră, orice rezultat, orice nume propriu) — "
        "recalculează fiecare operație scrisă și corecteaz-o dacă nu e exactă.\n"
        "2. Noțiuni sau cuvinte peste nivelul clasei — înlocuiește-le cu formulări potrivite vârstei.\n"
        "3. Propoziții trunchiate, fără verb, sau care doar numesc ideea fără să o explice.\n"
        f"4. Numărul de idei: trebuie să fie {count}.\n"
        "5. Greșeli de limbă română, inclusiv diacritice lipsă.\n\n"
        'Dacă slide-ul este deja corect, trimite "ok": true și aceleași idei, cu "fixes" gol. '
        'Altfel, trimite varianta corectată integral (toate ideile, nu doar cele schimbate) și scrie în "fixes" '
        "ce ai corectat, pe scurt. Păstrează îngroșările **...** și nu schimba subiectul slide-ului."
    )


def _notes_prompt(ctx: DeckContext, heading: str, bullets: List[str]) -> str:
    body = "\n".join(f"- {bullet}" for bullet in bullets)
    return (
        f"Slide-ul „{heading}” din lecția despre „{ctx.topic}” conține:\n{body}\n\n"
        "Scrie notița profesorului pentru acest slide: UNA sau DOUĂ propoziții, în română, "
        "pe care profesorul le poate spune cu voce tare când ajunge la slide — o explicație în plus, "
        "o întrebare pentru clasă, sau o legătură cu viața copiilor. "
        "Nu repeta textul slide-ului și nu te adresa elevilor la persoana a treia."
    )


def _visual_prompt(ctx: DeckContext, heading: str, bullets: List[str], hint: str, allowed) -> str:
    body = "\n".join(f"- {bullet}" for bullet in bullets)
    hint_line = f"\nPlanul sugera pentru acest slide: {hint}\n" if hint else ""
    return (
        "Decide dacă slide-ul de mai jos ar fi mai ușor de înțeles cu o diagramă sau un desen, "
        "sau dacă textul e deja suficient de clar fără una.\n\n"
        f"Slide: {heading}\n{body}\n"
        f"{hint_line}\n"
        "Alege UNUL dintre șabloane:\n"
        f"{visual_prompts.rules_block(allowed)}\n\n"
        'Completează și „title” (titlul diagramei, scurt) când alegi un șablon diferit de „none”. '
        "Mai bine „none” decât o diagramă care nu spune nimic sau care conține un număr inventat."
    )


def _structured_system(ctx: DeckContext) -> str:
    return ctx.system_prompt + _STRUCTURED_SYSTEM_SUFFIX


async def _write(ctx: DeckContext, brief: SlideBrief, want_note: bool, trace: agents.Trace) -> dict:
    return await agents.call_json(
        "slide_writer",
        _structured_system(ctx),
        _writer_prompt(ctx, brief, want_note),
        main_model=ctx.main_model,
        tool=WRITER_TOOL,
        trace=trace,
        step="write",
    )


async def _review(ctx: DeckContext, heading: str, bullets: List[str], trace: agents.Trace) -> dict:
    return await agents.call_json(
        "slide_reviewer",
        _structured_system(ctx),
        _reviewer_prompt(ctx, heading, bullets),
        main_model=ctx.main_model,
        tool=REVIEWER_TOOL,
        trace=trace,
        step="review",
    )


async def _notes(ctx: DeckContext, heading: str, bullets: List[str], trace: agents.Trace) -> str:
    data = await agents.call_json(
        "slide_notes",
        _structured_system(ctx),
        _notes_prompt(ctx, heading, bullets),
        main_model=ctx.main_model,
        tool=NOTES_TOOL,
        trace=trace,
        step="notes",
    )
    return str(data.get("note") or "").strip()


async def _visual(
    ctx: DeckContext, heading: str, bullets: List[str], hint: str, trace: agents.Trace
) -> tuple:
    """Returns (png_bytes|None, title, template) for this slide."""
    allowed = visual_prompts.allowed_templates(ctx.subject.visual_templates, ctx.free_drawing)
    if not allowed:
        trace.event("visual", "skip", detail="nicio diagramă permisă pentru această materie")
        return None, "", ""

    tool = visual_prompts.tool_schema(
        "trimite_diagrama",
        "Alege dacă slide-ului i se potrivește o diagramă, și completează șablonul.",
        allowed,
    )
    spec = await agents.call_json(
        "slide_visual",
        _structured_system(ctx),
        _visual_prompt(ctx, heading, bullets, hint, allowed),
        main_model=ctx.main_model,
        tool=tool,
        trace=trace,
        step="visual",
    )
    template = str(spec.get("template") or "none")
    if template == "none" or template not in allowed:
        trace.event("visual", "skip", detail="modelul a decis că nu e nevoie de diagramă")
        return None, "", ""

    free_description = ""
    if template == "free":
        body = "\n".join(f"- {bullet}" for bullet in bullets)
        free_description = (
            f"{str(spec.get('description') or '').strip()}\n\n"
            f"Slide-ul se numește „{heading}” și conține:\n{body}"
        ).strip()

    trace.event("draw", "start", detail=template)
    png = await visual_prompts.render(
        spec, ctx.colors, free_description=free_description, trace=trace, main_model=ctx.main_model
    )
    trace.event("draw", "ok" if png else "fail", detail=template)
    return png, visual_prompts.spec_title(spec), (template if png else "")


async def run_slide_agent(
    brief: SlideBrief,
    ctx: DeckContext,
    gate: asyncio.Semaphore,
    trace: agents.Trace,
) -> SlideOutcome:
    """The agent for one slide. Never raises: whatever fails, it returns a
    usable slide built from the best material it has."""
    label = f"Slide {brief.index + 1} · {brief.heading}"
    slide_trace = trace.child(f"slide-{brief.index + 1}", label)
    steps: List[dict] = []

    def note_step(step: str, status: str, detail: str = "") -> None:
        steps.append({"step": step, "status": status, "detail": detail})

    notes_role = agents.resolve("slide_notes", ctx.main_model)
    reviewer_role = agents.resolve("slide_reviewer", ctx.main_model)
    visual_role = agents.resolve("slide_visual", ctx.main_model)
    want_notes = bool(ctx.deck["include_notes"])
    # When the dedicated notes subagent is off but notes are still wanted,
    # the writer is asked for one inline — one fewer call, and the teacher
    # still gets the line they asked for in the deck house style.
    note_from_writer = want_notes and not notes_role.enabled

    heading = brief.heading
    bullets: List[str] = []
    notes = ""

    async with gate:
        try:
            written = await _write(ctx, brief, note_from_writer, slide_trace)
            heading = markdown_outline.clean_heading(written.get("heading")) or brief.heading
            bullets = _as_lines(written.get("bullets"), limit=int(ctx.deck["bullets_max"]) + 2)
            if note_from_writer:
                notes = str(written.get("note") or "").strip()
            note_step("write", "ok" if bullets else "fail")
        except AgentError as exc:
            logger.info("slide %d writer failed: %s", brief.index + 1, exc)
            note_step("write", "fail", str(exc)[:160])

    if not bullets:
        # The architect's own brief points are a worse slide than a written
        # one, but a far better slide than an empty one — and they were
        # produced by the same model, under the same system prompt.
        bullets = brief.points or [brief.heading]
        note_step("fallback", "ok", "s-au folosit ideile din planul arhitectului")

    fixes: List[str] = []
    if reviewer_role.enabled:
        async with gate:
            try:
                reviewed = await _review(ctx, heading, bullets, slide_trace)
                new_bullets = _as_lines(reviewed.get("bullets"), limit=int(ctx.deck["bullets_max"]) + 2)
                if new_bullets:
                    bullets = new_bullets
                    heading = markdown_outline.clean_heading(reviewed.get("heading")) or heading
                fixes = _as_lines(reviewed.get("fixes"), limit=6)
                note_step("review", "ok", "fără corecturi" if reviewed.get("ok") else f"{len(fixes)} corecturi")
            except AgentError as exc:
                note_step("review", "fail", str(exc)[:160])
    else:
        note_step("review", "off")

    # Notes and the visual both read the final text and nothing else, so
    # they are the one place in a slide agent where two subagents can run
    # at the same time.
    async def notes_task() -> str:
        if not want_notes:
            return ""
        if not notes_role.enabled:
            return notes
        async with gate:
            try:
                result = await _notes(ctx, heading, bullets, slide_trace)
                note_step("notes", "ok" if result else "fail")
                return result
            except AgentError as exc:
                note_step("notes", "fail", str(exc)[:160])
                return ""

    async def visual_task() -> tuple:
        if not visual_role.enabled or not ctx.deck["include_diagrams"]:
            note_step("visual", "off")
            return None, "", ""
        async with gate:
            try:
                png, title, template = await _visual(ctx, heading, bullets, brief.visual_hint, slide_trace)
                note_step("visual", "ok" if png else "skip", template)
                return png, title, template
            except AgentError as exc:
                note_step("visual", "fail", str(exc)[:160])
                return None, "", ""

    notes_result, visual_result = await asyncio.gather(notes_task(), visual_task())
    png, diagram_title, template = visual_result

    outcome = SlideOutcome(
        index=brief.index,
        heading=heading,
        bullets=bullets,
        notes=notes_result if want_notes else "",
        diagram=png,
        diagram_title=diagram_title,
        diagram_template=template,
        fixes=fixes,
        steps=steps,
    )
    slide_trace.event("slide", "ok", bullets=len(bullets), diagram=bool(png))
    return outcome
