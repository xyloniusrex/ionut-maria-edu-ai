"""The presentation orchestrator: an architect agent plans the deck, then
one agent per slide writes it (see `slide_agents.py`).

Why a plan at all, instead of asking one call for the finished deck: the
plan is cheap, it is what the teacher watches stream in (so the wait has
something honest in it from the first second), and it is the only thing
that can give a deck a shape — a sequence of pedagogical roles from the
subject's own arc (`subjects.SubjectProfile.slide_arc`) rather than seven
slides that each restate the topic.

The plan is written in the same Markdown the old single-call prompt used,
with two prefixed meta-lines per slide ("rol:" and "vizual:"), so
`markdown_outline.extract_outline` parses it unchanged and there is no
second format to maintain. Everything after parsing is per-slide and
parallel.

Fully degradable, at every level:
  - the plan fails to parse -> ValueError, which the skill turns into
    E_MARKDOWN_PARSE exactly as before;
  - a slide agent fails -> that slide falls back to its brief points
    (see `slide_agents.run_slide_agent`);
  - anything in a slide's subagents fails -> that slide loses its note or
    its picture, not its text.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import List, Optional

from . import agents, markdown_outline, slide_agents
from . import pptx_theme as theme_mod
from . import settings_store
from .prompts import grade_label
from .slide_agents import DeckContext, SlideBrief
from .subjects import SLIDE_ROLE_LABELS, ResolvedSubject

logger = logging.getLogger(__name__)

_ROLE_PREFIX = "rol:"
_VISUAL_PREFIX = "vizual:"


def plan_prompt(grade: int, subject: ResolvedSubject, topic: str, deck: dict) -> str:
    """The architect's prompt — the one streamed call of a presentation.

    Deliberately asks for *less* than the old single-call prompt did (no
    finished sentences, no bold terms, no teacher notes): everything it
    asks for is structure, which is what one call can do well for seven
    slides at once, and everything it leaves out is what the per-slide
    agents do better one slide at a time."""
    slides_min, slides_max = int(deck["slides_min"]), int(deck["slides_max"])
    count = str(slides_min) if slides_min == slides_max else f"{slides_min}-{slides_max}"
    arc = "\n".join(
        f"  - {role}: {SLIDE_ROLE_LABELS.get(role, role)}" for role in subject.slide_arc
    )
    return (
        f'Planifică o prezentare educațională despre „{topic}” (materia {subject.label}) '
        f"pentru {grade_label(grade)}, cu {count} slide-uri.\n\n"
        "Nu scrie încă textul slide-urilor — scrie PLANUL: ce slide-uri există, ce rol are fiecare "
        "și ce trebuie să acopere. Textul final îl scrie apoi, slide cu slide, câte un agent separat.\n\n"
        "Răspunde STRICT în acest format Markdown, fără text înainte sau după. Tot ce e între < > "
        "este o instrucțiune despre ce să pui acolo, nu text de copiat:\n\n"
        "# <titlul prezentării, specific subiectului>\n"
        "<subtitlul, pe linia următoare, ca propoziție separată — NU în paranteze "
        "și NU pe aceeași linie cu titlul>\n\n"
        "## <titlul primului slide>\n"
        f"- {_ROLE_PREFIX} <unul dintre rolurile de mai jos>\n"
        "- <ce trebuie să acopere acest slide — o idee, formulată scurt>\n"
        "- <a doua idee de acoperit>\n"
        f"- {_VISUAL_PREFIX} <ce desen sau diagramă ar ajuta pe acest slide, sau „nimic”>\n\n"
        "## <titlul celui de-al doilea slide>\n"
        "- <...>\n\n"
        "Rolurile potrivite pentru această materie, în ordinea recomandată:\n"
        f"{arc}\n\n"
        "Reguli:\n"
        "- Fiecare slide are exact o linie „rol:”, 2-3 linii cu ideile de acoperit, și o linie „vizual:”.\n"
        "- Slide-urile merg de la simplu la mai greu și nu se repetă între ele: fiecare aduce ceva nou.\n"
        "- Titlurile sunt specifice subiectului (nu „Introducere”, ci „De unde vine apa din robinet”).\n"
        "- Ideile de acoperit sunt scurte (maximum 12 cuvinte), pentru că sunt instrucțiuni, nu text final.\n"
        "- Ultimul slide recapitulează ce trebuie ținut minte."
    )


@dataclass
class DeckResult:
    outline: dict
    diagrams: List[Optional[bytes]]
    report: dict = field(default_factory=dict)


def _parse_briefs(outline: dict, slides_max: int) -> List[SlideBrief]:
    briefs: List[SlideBrief] = []
    for raw in outline.get("slides", [])[:slides_max]:
        role, visual_hint = "", ""
        points: List[str] = []
        for bullet in raw.get("bullets", []):
            text = str(bullet).strip()
            lowered = text.lower()
            if lowered.startswith(_ROLE_PREFIX):
                role = text[len(_ROLE_PREFIX) :].strip().lower()
            elif lowered.startswith(_VISUAL_PREFIX):
                hint = text[len(_VISUAL_PREFIX) :].strip()
                visual_hint = "" if hint.lower() in ("nimic", "niciun", "nimic.", "-") else hint
            elif text:
                points.append(markdown_outline.plain_text(text))
        briefs.append(
            SlideBrief(
                index=len(briefs),
                heading=markdown_outline.clean_heading(raw.get("heading")) or f"Slide {len(briefs) + 1}",
                points=points,
                role=role if role in SLIDE_ROLE_LABELS else "",
                visual_hint=visual_hint,
            )
        )
    return briefs


async def build_deck(
    raw_plan: str,
    *,
    grade: int,
    subject: ResolvedSubject,
    topic: str,
    deck: dict,
    system_prompt: str,
    main_model: str,
    trace: agents.Trace = agents.NULL_TRACE,
) -> DeckResult:
    """Runs the full deck pipeline on an architect plan and returns the
    assembled outline plus one optional diagram per slide.

    Raises ValueError only if the plan itself could not be parsed — every
    other failure degrades into a slightly poorer deck."""
    plan_outline = markdown_outline.extract_outline(markdown_outline.extract_markdown(raw_plan))
    briefs = _parse_briefs(plan_outline, int(deck["slides_max"]))
    if not briefs:
        raise ValueError("Planul nu conține niciun slide.")

    title = markdown_outline.clean_heading(plan_outline.get("title", "")) or topic
    subtitle = plan_outline.get("subtitle", "")
    headings = [brief.heading for brief in briefs]

    trace.child("architect", "Arhitect de prezentare").event(
        "plan", "ok", slides=len(briefs), roles=[b.role for b in briefs]
    )

    ctx = DeckContext(
        grade=grade,
        topic=topic,
        subject=subject,
        deck=deck,
        system_prompt=system_prompt,
        main_model=main_model,
        title=title,
        subtitle=subtitle,
        headings=headings,
        colors=theme_mod.theme_colors_dict(title, subtitle, " ".join(headings), deck=deck),
        free_drawing=settings_store.free_drawing_enabled(),
    )

    gate = agents.gate()
    outcomes = await asyncio.gather(
        *(slide_agents.run_slide_agent(brief, ctx, gate, trace) for brief in briefs)
    )
    outcomes = sorted(outcomes, key=lambda o: o.index)

    outline = {
        "title": title,
        "subtitle": subtitle,
        "slides": [outcome.slide() for outcome in outcomes],
    }
    diagrams = [outcome.diagram for outcome in outcomes]
    report = {
        "pipeline": "deck",
        "slides": [outcome.report() for outcome in outcomes],
        "diagram_count": sum(1 for d in diagrams if d),
        "fix_count": sum(len(outcome.fixes) for outcome in outcomes),
    }
    trace.child("deck", "Prezentare asamblată").event(
        "assemble", "ok", slides=len(outcomes), diagrams=report["diagram_count"]
    )
    return DeckResult(outline=outline, diagrams=diagrams, report=report)
