"""The quiz orchestrator: a planner agent decides what each question
tests, one agent writes each question, and a reviewer checks every marked
answer.

A quiz is the one artifact here where a single wrong detail makes the
whole thing harmful rather than merely weaker: a child who answers
correctly and is told they are wrong learns the opposite of the lesson.
Five questions written in one pass also overlap constantly — two questions
about the same fact, phrased differently — because nothing in that one
call is tracking coverage.

So: the planner assigns each question a distinct target and difficulty;
each question is written by its own agent, which sees the other questions'
targets and so has a reason not to duplicate them; and the reviewer does
the one check that matters most, on every question — is the answer marked
correct actually correct, and is every other option clearly wrong.

House style (how many questions, how many options, whether explanations
are written, the difficulty mix) comes from
`settings_store.get_quiz_settings`.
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

_TARGET_PREFIX = "vizează:"
_TARGET_PREFIX_ALT = "vizeaza:"
_DIFFICULTY_PREFIX = "dificultate:"

DIFFICULTY_PLAN = {
    "usor": "Toate întrebările ușoare: verifică doar ce a fost spus explicit în lecție.",
    "mixt": (
        "Amestecă dificultățile: prima întrebare ușoară (recunoaștere), cele din mijloc medii "
        "(înțelegere), ultima mai grea (aplicare într-o situație nouă)."
    ),
    "greu": (
        "Întrebări mai grele: aplicare și raționament, nu simplă recunoaștere — dar fără să "
        "depășească nivelul clasei."
    ),
}


def _question_tool(options: int, explanations: bool) -> dict:
    properties = {
        "question": {"type": "string", "description": "Textul întrebării, o singură propoziție."},
        "options": {
            "type": "array",
            "items": {"type": "string"},
            "description": f"Exact {options} variante de răspuns, scurte.",
        },
        "correct_index": {
            "type": "integer",
            "description": f"Poziția variantei corecte, de la 0 la {options - 1}.",
        },
    }
    required = ["question", "options", "correct_index"]
    if explanations:
        properties["explanation"] = {
            "type": "string",
            "description": "De ce este corect răspunsul, pe scurt, pe înțelesul copilului.",
        }
        required.append("explanation")
    return {
        "type": "function",
        "function": {
            "name": "trimite_intrebare",
            "description": "Trimite o singură întrebare cu variantele ei.",
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


REVIEWER_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_quiz_verificat",
        "description": "Trimite lista completă de întrebări, corectate unde a fost nevoie.",
        "parameters": {
            "type": "object",
            "properties": {
                "questions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "question": {"type": "string"},
                            "options": {"type": "array", "items": {"type": "string"}},
                            "correct_index": {"type": "integer"},
                            "explanation": {"type": "string"},
                        },
                        "required": ["question", "options", "correct_index"],
                    },
                },
                "fixes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["questions"],
        },
    },
}


@dataclass
class QuestionBrief:
    index: int
    label: str
    target: str = ""
    difficulty: str = ""


@dataclass
class QuizResult:
    quiz: dict
    report: dict = field(default_factory=dict)


def plan_prompt(grade: int, subject: ResolvedSubject, topic: str) -> str:
    quiz = settings_store.get_quiz_settings()
    count = int(quiz["questions"])
    return (
        f'Planifică un quiz cu {count} întrebări despre „{topic}” (materia {subject.label}) '
        f"pentru {grade_label(grade)}.\n\n"
        "Nu scrie încă întrebările — scrie PLANUL: ce verifică fiecare întrebare și cât de grea este. "
        "Întrebările în sine le scrie apoi câte un agent separat pentru fiecare.\n\n"
        "Răspunde STRICT în acest format Markdown, fără text înainte sau după:\n\n"
        "# <titlul quizului>\n\n"
        "## Întrebarea 1\n"
        f"- {_TARGET_PREFIX} <ce noțiune exactă verifică>\n"
        f"- {_DIFFICULTY_PREFIX} <ușoară | medie | grea>\n\n"
        "## Întrebarea 2\n"
        "- <...>\n\n"
        "Reguli:\n"
        f"- Exact {count} întrebări, fiecare verificând ALTCEVA — nicio suprapunere.\n"
        f"- {DIFFICULTY_PLAN.get(quiz['difficulty'], DIFFICULTY_PLAN['mixt'])}\n"
        "- Noțiunile vizate sunt din programa clasei, nu dinafara ei."
    )


def _parse_briefs(outline: dict, limit: int) -> List[QuestionBrief]:
    briefs: List[QuestionBrief] = []
    for raw in outline.get("slides", [])[:limit]:
        target, difficulty = "", ""
        for bullet in raw.get("bullets", []):
            text = str(bullet).strip()
            lowered = text.lower()
            if lowered.startswith(_TARGET_PREFIX) or lowered.startswith(_TARGET_PREFIX_ALT):
                target = text.split(":", 1)[1].strip()
            elif lowered.startswith(_DIFFICULTY_PREFIX):
                difficulty = text.split(":", 1)[1].strip()
            elif text and not target:
                target = markdown_outline.plain_text(text)
        briefs.append(
            QuestionBrief(
                index=len(briefs),
                label=str(raw.get("heading") or f"Întrebarea {len(briefs) + 1}").strip(),
                target=target,
                difficulty=difficulty,
            )
        )
    return briefs


def _writer_prompt(
    brief: QuestionBrief,
    briefs: List[QuestionBrief],
    topic: str,
    subject: ResolvedSubject,
    quiz: dict,
) -> str:
    others = "\n".join(
        f"  {b.index + 1}. {b.target or b.label}" + (" ← a ta" if b.index == brief.index else "")
        for b in briefs
    )
    options = int(quiz["options"])
    explanation_line = (
        "- Completează și „explanation”: de ce e corect răspunsul, într-o propoziție pe înțelesul copilului.\n"
        if quiz["include_explanations"]
        else "- Nu completa „explanation”.\n"
    )
    return (
        f'Quizul este despre „{topic}” (materia {subject.label}) și are {len(briefs)} întrebări, '
        f"fiecare pe altă noțiune:\n{others}\n\n"
        f"Scrie DOAR întrebarea {brief.index + 1}"
        + (f", care verifică: {brief.target}" if brief.target else "")
        + (f" (dificultate: {brief.difficulty})" if brief.difficulty else "")
        + ".\n\n"
        "Reguli:\n"
        f"- Exact {options} variante de răspuns, scurte și de lungimi apropiate.\n"
        "- O singură variantă corectă, iar celelalte clar greșite (nu „aproape corecte”, "
        "nu două variante care ar putea fi amândouă corecte).\n"
        "- Variantele greșite sunt greșeli pe care un copil le-ar face cu adevărat, nu absurdități.\n"
        "- Nu folosi „toate variantele de mai sus”, „niciuna”, și nu numerota variantele în text.\n"
        "- Întrebarea se înțelege singură, fără să fi citit lecția.\n"
        f"- „correct_index” este poziția variantei corecte (0 = prima), și trebuie să fie corectă.\n"
        f"{explanation_line}"
    )


def _reviewer_prompt(questions: List[dict], topic: str, subject: ResolvedSubject, grade: int) -> str:
    lines = []
    for i, q in enumerate(questions):
        options = q.get("options") or []
        marked = q.get("correct_index", 0)
        rendered = "\n".join(
            f"     {'[corect]' if j == marked else '        '} {j}. {opt}" for j, opt in enumerate(options)
        )
        lines.append(f"  {i + 1}. {q.get('question', '')}\n{rendered}")
    body = "\n".join(lines)
    return (
        f"Verifică quizul de mai jos ({subject.label}, „{topic}”, {grade_label(grade)}), "
        "întrebare cu întrebare.\n\n"
        "Pentru fiecare întrebare, verifică în această ordine:\n"
        "1. Răspunsul marcat [corect] este chiar corect? Dacă nu, mută „correct_index” pe cel corect "
        "(sau corectează varianta, dacă niciuna nu e corectă).\n"
        "2. Mai există vreo altă variantă care ar putea fi considerată corectă? Dacă da, rescrie-o "
        "ca să fie clar greșită.\n"
        "3. Întrebarea și variantele sunt potrivite clasei, corecte gramatical, cu diacritice?\n"
        "4. Explicația spune de ce e corect răspunsul marcat (nu altul)?\n\n"
        "Trimite ÎNAPOI TOATE întrebările, în aceeași ordine și în același format, corectate unde a fost "
        'nevoie, și scrie în „fixes” ce ai schimbat (gol dacă nu ai schimbat nimic).\n\n'
        f"Quizul:\n{body}"
    )


def _normalize_question(raw: dict, options_wanted: int, explanations: bool) -> Optional[dict]:
    """One question, validated into the shape the quiz player and the
    editor consume. Returns None for anything unusable — a question with
    one option, or with a correct_index pointing nowhere, is worse than no
    question at all."""
    if not isinstance(raw, dict):
        return None
    question = str(raw.get("question") or "").strip()
    options = [str(o).strip() for o in (raw.get("options") or []) if str(o).strip()]
    if not question or len(options) < 2:
        return None
    options = options[:options_wanted] if len(options) > options_wanted else options
    try:
        correct = int(raw.get("correct_index", 0))
    except (TypeError, ValueError):
        correct = 0
    if not (0 <= correct < len(options)):
        correct = 0
    result = {"question": question, "options": options, "correct_index": correct}
    explanation = str(raw.get("explanation") or "").strip()
    if explanations and explanation:
        result["explanation"] = explanation
    return result


async def build_quiz(
    raw_plan: str,
    *,
    grade: int,
    subject: ResolvedSubject,
    topic: str,
    system_prompt: str,
    main_model: str,
    trace: agents.Trace = agents.NULL_TRACE,
) -> QuizResult:
    """Runs the full quiz pipeline on a planner's plan. Raises ValueError
    only if the plan didn't parse or no question survived validation."""
    quiz_settings = settings_store.get_quiz_settings()
    count = int(quiz_settings["questions"])
    plan_trace = trace.child("planner", "Arhitect de quiz")

    # A quiz used to be the one pipeline whose plan failing killed the
    # whole generation — every other one degrades. It does not any more:
    # the plan's job is to spread the questions over distinct notions, so
    # without it the question agents simply work from the topic alone.
    # Worse than a planned quiz, immeasurably better than an error.
    plan_outline: dict = {}
    briefs: List[QuestionBrief] = []
    try:
        plan_outline = markdown_outline.extract_outline(markdown_outline.extract_markdown(raw_plan))
        briefs = _parse_briefs(plan_outline, count)
    except ValueError as exc:
        logger.info("quiz plan unusable, writing without it: %s", exc)

    if not briefs:
        briefs = [QuestionBrief(index=i, label=f"Întrebarea {i + 1}") for i in range(count)]
        plan_trace.event(
            "plan", "fail", detail="planul nu a putut fi citit; întrebările se scriu fără plan"
        )

    title = plan_outline.get("title", "") or f"Quiz: {topic}"
    options_wanted = int(quiz_settings["options"])
    explanations = bool(quiz_settings["include_explanations"])
    structured_system = system_prompt + (
        "\n\nRăspunzi STRICT apelând funcția dată, cu valorile cerute, fără text în plus."
    )
    tool = _question_tool(options_wanted, explanations)

    if plan_outline:
        plan_trace.event("plan", "ok", questions=len(briefs))

    gate = agents.gate()
    steps: List[dict] = []

    async def write(brief: QuestionBrief) -> Optional[dict]:
        q_trace = trace.child(f"question-{brief.index + 1}", f"Întrebarea {brief.index + 1}")
        def usable(data: dict) -> None:
            # Checked inside the agent's retry loop: an answer with one
            # option or no question text used to come back "ok" (a green
            # tick in the agent list) and then be dropped here, leaving
            # the teacher with four questions out of five planned and no
            # failure shown anywhere.
            if _normalize_question(data, options_wanted, explanations) is None:
                raise ValueError("întrebare inutilizabilă (fără text sau cu mai puțin de 2 variante)")

        async with gate:
            try:
                data = await agents.call_json(
                    "quiz_writer",
                    structured_system,
                    _writer_prompt(brief, briefs, topic, subject, quiz_settings),
                    main_model=main_model,
                    tool=tool,
                    trace=q_trace,
                    step="write",
                    validate=usable,
                )
                question = _normalize_question(data, options_wanted, explanations)
                steps.append(
                    {"step": "write", "status": "ok" if question else "fail", "detail": brief.target or brief.label}
                )
                return question
            except AgentError as exc:
                steps.append({"step": "write", "status": "fail", "detail": str(exc)[:160]})
                return None

    written = await asyncio.gather(*(write(brief) for brief in briefs))
    questions = [q for q in written if q]
    if not questions:
        raise ValueError("Niciun agent de întrebare nu a produs o întrebare validă.")

    fixes: List[str] = []
    reviewer = agents.resolve("quiz_reviewer", main_model)
    if reviewer.enabled:
        review_trace = trace.child("reviewer", "Verificarea răspunsurilor")
        try:
            data = await agents.call_json(
                "quiz_reviewer",
                structured_system,
                _reviewer_prompt(questions, topic, subject, grade),
                main_model=main_model,
                tool=REVIEWER_TOOL,
                trace=review_trace,
                step="review",
            )
            reviewed = [
                _normalize_question(q, options_wanted, explanations) for q in (data.get("questions") or [])
            ]
            reviewed = [q for q in reviewed if q]
            # Only accept a review that returned the whole quiz: a partial
            # list means it answered about a subset, and silently dropping
            # questions is the one failure a teacher wouldn't notice.
            if len(reviewed) == len(questions):
                questions = reviewed
                fixes = [str(f).strip() for f in (data.get("fixes") or []) if str(f).strip()][:8]
                steps.append({"step": "review", "status": "ok", "detail": f"{len(fixes)} corecturi"})
            else:
                steps.append(
                    {"step": "review", "status": "skip", "detail": "verificarea nu a întors toate întrebările"}
                )
        except AgentError as exc:
            steps.append({"step": "review", "status": "fail", "detail": str(exc)[:160]})
    else:
        steps.append({"step": "review", "status": "off", "detail": ""})

    return QuizResult(
        quiz={"title": title, "questions": questions},
        report={
            "pipeline": "quiz",
            "questions": [
                {"index": b.index, "target": b.target, "difficulty": b.difficulty} for b in briefs
            ],
            "steps": steps,
            "fixes": fixes,
        },
    )
