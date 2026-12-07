"""The lesson/story orchestrator: a planner agent splits the material into
sections, then one agent writes each section, and a reviewer reads the
assembled whole.

The same argument as for decks (`deck_pipeline.py`), applied to prose. One
call writing a 300-word lesson in a single pass produces a predictable
shape: a strong first paragraph, a vague middle, and a recap that repeats
the first paragraph. Writing section by section, each with the full
context of what the others cover, is what makes the middle carry its own
weight — and it is what lets the recap actually recap.

A story and a lesson share this pipeline but not its output shape: a
lesson keeps its section headings (they are how a child finds their way
back to a part), a story must read as continuous narrative and gets none.
That is the `shape` argument, and the only thing that differs between the
two skills here.

House style (how many sections, how long, whether there is a recap or a
reflection question) comes from `settings_store.get_text_settings`, so the
same knobs the deck has for presentations exist for prose.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import List, Optional

from . import agents, markdown_outline, settings_store
from .agents import AgentError
from .prompts import grade_label
from .subjects import ResolvedSubject

logger = logging.getLogger(__name__)

LESSON = "lesson"
STORY = "story"

_ROLE_PREFIX = "rol:"

WRITER_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_sectiune",
        "description": "Trimite textul final al acestei secțiuni.",
        "parameters": {
            "type": "object",
            "properties": {
                "heading": {"type": "string"},
                "text": {
                    "type": "string",
                    "description": "Textul secțiunii, în paragrafe scurte, fără titlu în interior.",
                },
            },
            "required": ["text"],
        },
    },
}

REVIEWER_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_text_verificat",
        "description": "Trimite textul final, corectat și netezit.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "fixes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["text"],
        },
    },
}


@dataclass
class SectionBrief:
    index: int
    heading: str
    points: List[str] = field(default_factory=list)
    role: str = ""


@dataclass
class TextResult:
    text: str
    report: dict = field(default_factory=dict)


def plan_prompt(shape: str, grade: int, subject: ResolvedSubject, topic: str) -> str:
    """The planner's prompt — the streamed call of a lesson or a story."""
    text_settings = settings_store.get_text_settings()
    low, high = int(text_settings["sections_min"]), int(text_settings["sections_max"])
    count = str(low) if low == high else f"{low}-{high}"
    words = f"{int(text_settings['words_min'])}-{int(text_settings['words_max'])}"

    if shape == STORY:
        what = (
            f'o poveste scurtă ({words} de cuvinte) care învață un copil despre „{topic}” '
            f"(materia {subject.label})"
        )
        arc = (
            "Rolurile scenelor, în ordine: început (cine și unde), încurcătură (ce nu merge), "
            "încercare (ce face personajul), descoperire (ideea educativă), încheiere (ce a învățat)."
        )
    else:
        what = f'o lecție scurtă ({words} de cuvinte) despre „{topic}” (materia {subject.label})'
        arc = (
            "Rolurile secțiunilor, în ordine: introducere (de ce contează), noțiunea explicată, "
            "exemplu concret, exercițiu sau întrebare, recapitulare."
        )

    extra = []
    if text_settings["include_recap"]:
        extra.append(
            'Ultima secțiune se numește exact „Să ținem minte” și adună 2-3 idei esențiale.'
        )
    if text_settings["include_question"]:
        extra.append("Adaugă, la ultima secțiune, o întrebare de reflecție pentru elev.")

    return (
        f"Planifică {what}, pentru {grade_label(grade)}, în {count} secțiuni.\n\n"
        "Nu scrie încă textul — scrie PLANUL: ce secțiuni există și ce acoperă fiecare. "
        "Textul final îl scrie apoi câte un agent separat pentru fiecare secțiune.\n\n"
        "Răspunde STRICT în acest format Markdown, fără text înainte sau după:\n\n"
        f"# <titlul materialului>\n\n"
        "## <numele primei secțiuni>\n"
        f"- {_ROLE_PREFIX} <rolul secțiunii>\n"
        "- <ce trebuie să conțină, scurt>\n"
        "- <a doua idee de acoperit>\n\n"
        "## <numele celei de-a doua secțiuni>\n"
        "- <...>\n\n"
        f"{arc}\n"
        + ("".join(f"- {line}\n" for line in extra) if extra else "")
        + "- Ideile de acoperit sunt scurte (maximum 12 cuvinte) — sunt instrucțiuni, nu text final.\n"
        "- Secțiunile nu se repetă între ele."
    )


def _parse_briefs(outline: dict, limit: int) -> List[SectionBrief]:
    briefs: List[SectionBrief] = []
    for raw in outline.get("slides", [])[:limit]:
        role = ""
        points: List[str] = []
        for bullet in raw.get("bullets", []):
            text = str(bullet).strip()
            if text.lower().startswith(_ROLE_PREFIX):
                role = text[len(_ROLE_PREFIX) :].strip()
            elif text:
                points.append(markdown_outline.plain_text(text))
        briefs.append(
            SectionBrief(
                index=len(briefs),
                heading=str(raw.get("heading") or "").strip() or f"Partea {len(briefs) + 1}",
                points=points,
                role=role,
            )
        )
    return briefs


def _writer_prompt(
    shape: str,
    brief: SectionBrief,
    briefs: List[SectionBrief],
    topic: str,
    subject: ResolvedSubject,
    words_per_section: int,
) -> str:
    plan = "\n".join(
        f"  {b.index + 1}. {b.heading}" + (" ← secțiunea ta" if b.index == brief.index else "")
        for b in briefs
    )
    points = "\n".join(f"- {point}" for point in brief.points) or "- (planul nu a dat detalii)"
    role_line = f"Rolul secțiunii: {brief.role}.\n" if brief.role else ""
    unit = "povestea" if shape == STORY else "lecția"
    continuity = (
        "Scrie-o ca parte dintr-o poveste continuă: leagă-te de ce s-a întâmplat în scena "
        "anterioară, fără să o repeți, și nu încheia povestea dacă nu e ultima scenă."
        if shape == STORY
        else "Scrie doar despre ce îi revine acestei secțiuni: nu relua ce acoperă celelalte "
        "și nu trage concluzia finală dacă nu e ultima secțiune."
    )
    return (
        f'{unit.capitalize()} este despre „{topic}” (materia {subject.label}) și are '
        f"{len(briefs)} secțiuni:\n{plan}\n\n"
        f"Scrie DOAR secțiunea {brief.index + 1}, „{brief.heading}”.\n"
        f"{role_line}"
        f"Planul cere ca ea să conțină:\n{points}\n\n"
        "Reguli:\n"
        f"- Aproximativ {words_per_section} de cuvinte, în paragrafe de 2-4 propoziții.\n"
        f"- {continuity}\n"
        "- Nu scrie titlul secțiunii în text (titlul e adăugat automat) și nu folosi liste cu "
        "liniuțe decât dacă secțiunea chiar le cere.\n"
        "- Fără emoji, fără tabele, fără linkuri."
    )


def _assemble(shape: str, title: str, sections: List[tuple]) -> str:
    parts = [f"# {title}", ""]
    for heading, body in sections:
        if not body.strip():
            continue
        if shape == LESSON:
            parts.append(f"## {heading}")
            parts.append("")
        parts.append(body.strip())
        parts.append("")
    return "\n".join(parts).strip() + "\n"


def _reviewer_prompt(shape: str, text: str, subject: ResolvedSubject) -> str:
    unit = "povestea" if shape == STORY else "lecția"
    return (
        f"Citește {unit} de mai jos, scrisă pe bucăți de mai mulți agenți, și trimite-o "
        "înapoi ca un singur text curat.\n\n"
        "Ce ai de făcut:\n"
        "- Netezește trecerile dintre secțiuni, ca textul să curgă ca scris de o singură persoană.\n"
        "- Scoate repetițiile și propozițiile care spun același lucru de două ori.\n"
        f"- Corectează greșelile de limbă română, diacriticele, și orice afirmație greșită la {subject.label}.\n"
        "- Păstrează structura (titlul, titlurile de secțiuni dacă există) și lungimea aproximativă.\n"
        "- Nu adăuga secțiuni noi și nu schimba subiectul.\n\n"
        f"Textul:\n{text}"
    )


async def build_text(
    raw_plan: str,
    *,
    shape: str,
    grade: int,
    subject: ResolvedSubject,
    topic: str,
    system_prompt: str,
    main_model: str,
    trace: agents.Trace = agents.NULL_TRACE,
) -> TextResult:
    """Runs the full prose pipeline on a planner's plan and returns the
    assembled text. Raises ValueError only if the plan didn't parse."""
    plan_outline = markdown_outline.extract_outline(markdown_outline.extract_markdown(raw_plan))
    text_settings = settings_store.get_text_settings()
    briefs = _parse_briefs(plan_outline, int(text_settings["sections_max"]))
    if not briefs:
        raise ValueError("Planul nu conține nicio secțiune.")

    title = plan_outline.get("title", "") or topic
    words_per_section = max(40, int(text_settings["words_max"]) // max(1, len(briefs)))
    structured_system = system_prompt + (
        "\n\nRăspunzi STRICT apelând funcția dată, cu valorile cerute, fără text în plus."
    )

    trace.child("planner", "Arhitect de text").event("plan", "ok", sections=len(briefs))

    gate = agents.gate()
    steps: List[dict] = []

    async def write(brief: SectionBrief) -> tuple:
        section_trace = trace.child(f"section-{brief.index + 1}", f"Secțiunea {brief.index + 1} · {brief.heading}")
        async with gate:
            try:
                data = await agents.call_json(
                    "text_writer",
                    structured_system,
                    _writer_prompt(shape, brief, briefs, topic, subject, words_per_section),
                    main_model=main_model,
                    tool=WRITER_TOOL,
                    trace=section_trace,
                    step="write",
                )
                body = str(data.get("text") or "").strip()
                heading = str(data.get("heading") or brief.heading).strip() or brief.heading
                steps.append({"step": "write", "status": "ok" if body else "fail", "detail": brief.heading})
                if body:
                    return heading, body
            except AgentError as exc:
                steps.append({"step": "write", "status": "fail", "detail": str(exc)[:160]})
        # Degraded section: the planner's own points, as prose-ish lines.
        fallback = " ".join(brief.points)
        steps.append({"step": "fallback", "status": "ok", "detail": brief.heading})
        return brief.heading, fallback

    sections = await asyncio.gather(*(write(brief) for brief in briefs))
    text = _assemble(shape, title, list(sections))

    fixes: List[str] = []
    reviewer = agents.resolve("text_reviewer", main_model)
    if reviewer.enabled:
        review_trace = trace.child("reviewer", "Verificare finală a textului")
        try:
            data = await agents.call_json(
                "text_reviewer",
                structured_system,
                _reviewer_prompt(shape, text, subject),
                main_model=main_model,
                tool=REVIEWER_TOOL,
                trace=review_trace,
                step="review",
            )
            reviewed = str(data.get("text") or "").strip()
            # A reviewer that came back with a fraction of the text has
            # summarized instead of reviewing — keep the assembled version.
            if reviewed and len(reviewed) > len(text) * 0.6:
                text = reviewed if reviewed.endswith("\n") else reviewed + "\n"
                fixes = [str(f).strip() for f in (data.get("fixes") or []) if str(f).strip()][:6]
                steps.append({"step": "review", "status": "ok", "detail": f"{len(fixes)} corecturi"})
            else:
                steps.append({"step": "review", "status": "skip", "detail": "răspuns prea scurt"})
        except AgentError as exc:
            steps.append({"step": "review", "status": "fail", "detail": str(exc)[:160]})
    else:
        steps.append({"step": "review", "status": "off", "detail": ""})

    return TextResult(
        text=text,
        report={
            "pipeline": "text",
            "shape": shape,
            "sections": [{"index": b.index, "heading": b.heading, "role": b.role} for b in briefs],
            "steps": steps,
            "fixes": fixes,
        },
    )
