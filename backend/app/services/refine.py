"""The follow-up pass: changing material that already exists, in words.

Everything else in the harness generates from a topic. This generates
from *what is already on screen* plus one sentence from the teacher —
"slide-ul 3 e prea greu", "adaugă un exemplu cu bani", "scoate ultima
întrebare". That is a different job from generating, and it needs a
different shape:

  - the current artifact goes *into* the prompt, in full, so the model
    changes it rather than writing a new one from the same topic;
  - the answer comes back as the whole artifact, not a diff. Measured
    against the obvious alternative (ask for a patch — "slide 3, bullet
    2, replace with..."), a full rewrite is both more reliable and
    cheaper to validate: there is no patch language for a model to get
    subtly wrong, and the result is checked by the same validators a
    generated artifact goes through;
  - it names what it changed (`modificari`), which is the only part a
    teacher can read faster than re-reading the material itself.

What the model is *not* told about, and therefore cannot lose: the
teacher's own slide positions (`boxes`) and the teacher notes it wasn't
asked to touch. Those are merged back from the current artifact here, by
heading, which is also how `slide_map` is built so the editor can carry
each slide's generated diagram across the change.

The artifact envelope on the wire is the same one `/api/save-edit`
already uses — `{"outline": ...}`, `{"quiz": ...}`, `{"text": ...}`,
`{"source": ...}` — so the editor hands the same object to both and a
refined artifact is saved by exactly the code path a hand-edited one is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from . import markdown_outline, python_sandbox
from .json_extract import extract_json

# The agent role whose model/temperature/token budget this runs with, so
# the follow-up is tunable (and switchable off) from Settings -> Agenți
# like every other call the harness makes.
ROLE = "reviser"

# How many earlier instructions are replayed into the prompt. The whole
# conversation is deliberately *not* sent as multi-turn messages: each
# turn's artifact was different, so replaying them as messages would show
# the model several contradictory versions of the same deck. The
# instructions alone are what carry over ("make it shorter" then "now add
# a slide" — the second must not undo the first), and six is well past
# what a teacher refers back to.
HISTORY_LIMIT = 6

# A note the model didn't return, on a slide whose heading didn't change,
# is a note it wasn't asked about — not one it deleted.
_MAX_BULLETS = 12


class RefineError(ValueError):
    """The model's answer could not be read as the artifact it was asked
    for. A ValueError subclass so the router turns it into the same
    structured parse error a malformed generation produces."""


@dataclass(frozen=True)
class RefineSpec:
    """How one skill's artifact is shown to the model and read back."""

    kind: str
    # What to call the thing in the prompt — "prezentarea", "lecția".
    noun: str
    tool: dict
    # current envelope -> the material, as the prompt should show it
    render: Callable[[dict], str]
    # (raw answer, current envelope) -> new envelope, with everything the
    # model wasn't asked about merged back in
    parse: Callable[[str, dict], dict]
    rules: str


def _summary(payload: dict) -> List[str]:
    raw = payload.get("modificari")
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    return [" ".join(str(line).split())[:200] for line in raw if str(line).strip()][:20]


def _text_field(payload: dict, *names: str) -> str:
    for name in names:
        value = payload.get(name)
        if isinstance(value, str) and value.strip():
            return value
    return ""


# --- prezentare ---------------------------------------------------------

_DECK_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_prezentarea_modificata",
        "description": "Trimite prezentarea întreagă, după ce ai făcut modificările cerute.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Titlul prezentării."},
                "subtitle": {"type": "string", "description": "Subtitlul prezentării."},
                "slides": {
                    "type": "array",
                    "description": "TOATE slide-urile, în ordine — și cele nemodificate.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "heading": {"type": "string"},
                            "bullets": {"type": "array", "items": {"type": "string"}},
                            "notes": {"type": "string", "description": "Notița profesorului."},
                        },
                        "required": ["heading", "bullets"],
                    },
                },
                "modificari": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ce ai schimbat — o linie scurtă per modificare.",
                },
            },
            "required": ["title", "slides", "modificari"],
        },
    },
}


# The labels `_render_deck` writes, as they come back when a model copies
# them into the fields it returns. Defined before both deck functions;
# the quiz's equivalents live next to `_parse_quiz`.
_SLIDE_LABEL = re.compile(r"^\s*SLIDE\s+\d+\s*[:.)-]\s*", re.IGNORECASE)
_BULLET_LABEL = re.compile(r"^-\s+")
_NOTES_LABEL = re.compile(r"^\s*NOTIȚĂ\s*:\s*", re.IGNORECASE)
_TITLE_LABEL = re.compile(r"^\s*TITLU\s*:\s*", re.IGNORECASE)
_SUBTITLE_LABEL = re.compile(r"^\s*SUBTITLU\s*:\s*", re.IGNORECASE)


def _render_deck(envelope: dict) -> str:
    outline = envelope.get("outline") or {}
    lines = [f"TITLU: {outline.get('title', '')}"]
    subtitle = outline.get("subtitle") or ""
    if subtitle:
        lines.append(f"SUBTITLU: {subtitle}")
    for i, slide in enumerate(outline.get("slides") or [], start=1):
        lines.append("")
        lines.append(f"SLIDE {i}: {slide.get('heading', '')}")
        for bullet in slide.get("bullets") or []:
            lines.append(f"- {bullet}")
        notes = slide.get("notes") or ""
        if notes:
            lines.append(f"NOTIȚĂ: {notes}")
    return "\n".join(lines)


def _parse_deck(raw: str, envelope: dict) -> dict:
    payload = _as_object(raw)
    current = (envelope.get("outline") or {}).get("slides") or []
    # Heading -> the slide it came from, for inheriting what the model was
    # never shown (the teacher's boxes) or didn't return (a note).
    by_heading: Dict[str, int] = {}
    for i, slide in enumerate(current):
        heading = markdown_outline.plain_text(str(slide.get("heading") or "")).strip().lower()
        if heading:
            by_heading.setdefault(heading, i)

    slides: List[dict] = []
    slide_map: List[Optional[int]] = []
    for raw_slide in payload.get("slides") or []:
        if not isinstance(raw_slide, dict):
            continue
        # Cleaned the same way a generated heading is: a model filling a
        # structured field still occasionally prefixes it with "## ".
        # And the "SLIDE n:" label `_render_deck` showed it is stripped
        # too — echoed back (measured: on every slide of a refined deck),
        # it ended up on the slide itself and broke the by-heading match
        # below, so every slide also lost the teacher's box layout.
        heading = _SLIDE_LABEL.sub("", markdown_outline.clean_heading(raw_slide.get("heading")))
        bullets = [
            _BULLET_LABEL.sub("", " ".join(str(b).split()))
            for b in (raw_slide.get("bullets") or [])
            if str(b).strip()
        ][:_MAX_BULLETS]
        if not heading and not bullets:
            continue
        source = by_heading.get(markdown_outline.plain_text(heading).strip().lower())
        previous = current[source] if source is not None else {}
        slide = {"heading": heading, "bullets": bullets}
        notes = _NOTES_LABEL.sub("", _text_field(raw_slide, "notes").strip())
        if notes:
            slide["notes"] = " ".join(notes.split())
        elif previous.get("notes"):
            slide["notes"] = previous["notes"]
        if isinstance(previous.get("boxes"), dict):
            slide["boxes"] = previous["boxes"]
        slides.append(slide)
        slide_map.append(source)

    if not slides:
        raise RefineError("Răspunsul nu conține niciun slide.")

    outline = {
        "title": _TITLE_LABEL.sub("", markdown_outline.clean_heading(_text_field(payload, "title")))
        or (envelope.get("outline") or {}).get("title", ""),
        "subtitle": _SUBTITLE_LABEL.sub("", " ".join(_text_field(payload, "subtitle").split())),
        "slides": slides,
    }
    previous_boxes = (envelope.get("outline") or {}).get("boxes")
    if isinstance(previous_boxes, dict):
        outline["boxes"] = previous_boxes
    return {"outline": outline, "slide_map": slide_map, "summary": _summary(payload)}


# --- quiz ---------------------------------------------------------------

_QUIZ_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_quizul_modificat",
        "description": "Trimite quiz-ul întreg, după ce ai făcut modificările cerute.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "questions": {
                    "type": "array",
                    "description": "TOATE întrebările, în ordine — și cele nemodificate.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "question": {"type": "string"},
                            "options": {"type": "array", "items": {"type": "string"}},
                            "correct_index": {
                                "type": "integer",
                                "description": "Poziția răspunsului corect, numărată de la 0.",
                            },
                            "explanation": {"type": "string"},
                        },
                        "required": ["question", "options", "correct_index"],
                    },
                },
                "modificari": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ce ai schimbat — o linie scurtă per modificare.",
                },
            },
            "required": ["title", "questions", "modificari"],
        },
    },
}


def _render_quiz(envelope: dict) -> str:
    quiz = envelope.get("quiz") or {}
    lines = [f"TITLU: {quiz.get('title', '')}"]
    for i, question in enumerate(quiz.get("questions") or [], start=1):
        lines.append("")
        lines.append(f"ÎNTREBAREA {i}: {question.get('question', '')}")
        correct = question.get("correct_index")
        for j, option in enumerate(question.get("options") or []):
            mark = "  [CORECT] " if j == correct else "  "
            lines.append(f"{mark}{j}. {option}")
        explanation = question.get("explanation") or ""
        if explanation:
            lines.append(f"EXPLICAȚIE: {explanation}")
    return "\n".join(lines)


# `_render_quiz` shows the model labelled lines ("ÎNTREBAREA 3: ...",
# "  [CORECT] 0. 8"), and models copy those labels back into the fields
# they return — measured: every question of a refined quiz came back
# prefixed "ÎNTREBAREA n:" and its options as "0. 8", "1. 22", which the
# quiz player then shows to the children.
_QUESTION_LABEL = re.compile(r"^\s*ÎNTREBAREA\s+\d+\s*[:.)-]\s*", re.IGNORECASE)
_CORRECT_LABEL = re.compile(r"^\s*\[CORECT\]\s*", re.IGNORECASE)
_EXPLANATION_LABEL = re.compile(r"^\s*EXPLICAȚIE\s*:\s*", re.IGNORECASE)
_OPTION_INDEX = re.compile(r"^(\d+)\.\s+")


def _strip_option_indexes(options: List[str]) -> List[str]:
    """Removes "0. " / "1. " prefixes only when *every* option carries its
    own index in order — the shape of an echoed label. A genuine answer
    that happens to start with a number ("5. clasa") is left alone."""
    options = [_CORRECT_LABEL.sub("", o) for o in options]
    matches = [_OPTION_INDEX.match(o) for o in options]
    if all(m and int(m.group(1)) == i for i, m in enumerate(matches)):
        return [o[m.end():] for o, m in zip(options, matches)]
    return options


def _parse_quiz(raw: str, envelope: dict) -> dict:
    payload = _as_object(raw)
    questions: List[dict] = []
    for raw_question in payload.get("questions") or []:
        if not isinstance(raw_question, dict):
            continue
        text = _QUESTION_LABEL.sub("", " ".join(str(raw_question.get("question") or "").split()))
        options = _strip_option_indexes(
            [" ".join(str(o).split()) for o in (raw_question.get("options") or []) if str(o).strip()]
        )
        if not text or len(options) < 2:
            continue
        try:
            correct = int(raw_question.get("correct_index", 0))
        except (TypeError, ValueError):
            correct = 0
        question = {
            "question": text,
            "options": options,
            # Clamped, never dropped: a quiz whose marked answer points
            # past the end of its own options is the one failure that
            # teaches children the wrong thing.
            "correct_index": max(0, min(len(options) - 1, correct)),
        }
        explanation = _EXPLANATION_LABEL.sub("", _text_field(raw_question, "explanation").strip())
        if explanation:
            question["explanation"] = explanation
        questions.append(question)

    if not questions:
        raise RefineError("Răspunsul nu conține nicio întrebare validă.")
    return {
        "quiz": {
            "title": _TITLE_LABEL.sub("", " ".join(_text_field(payload, "title").split()))
            or (envelope.get("quiz") or {}).get("title", ""),
            "questions": questions,
        },
        "summary": _summary(payload),
    }


# --- lecție / poveste ---------------------------------------------------

_TEXT_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_textul_modificat",
        "description": "Trimite textul întreg, după ce ai făcut modificările cerute.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Textul complet în Markdown, nu doar partea schimbată.",
                },
                "modificari": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ce ai schimbat — o linie scurtă per modificare.",
                },
            },
            "required": ["text", "modificari"],
        },
    },
}


def _render_text(envelope: dict) -> str:
    return str(envelope.get("text") or "")


def _parse_text(raw: str, envelope: dict) -> dict:
    """Unlike the deck and the quiz, prose has no shape to fail against —
    so a model that ignored the tool call and simply answered with the
    rewritten lesson has still given a perfectly usable answer, and that
    is what the fallback here keeps."""
    try:
        payload = _as_object(raw)
    except RefineError:
        text = raw.strip()
        if not text:
            raise
        return {"text": text, "summary": []}
    text = _text_field(payload, "text", "markdown")
    if not text.strip():
        raise RefineError("Răspunsul nu conține text.")
    return {"text": text.strip(), "summary": _summary(payload)}


# --- animatie -----------------------------------------------------------

_ANIMATION_TOOL = {
    "type": "function",
    "function": {
        "name": "trimite_codul_modificat",
        "description": "Trimite scriptul Python întreg, după ce ai făcut modificările cerute.",
        "parameters": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "Scriptul Python complet, care salvează un GIF în animation.gif.",
                },
                "modificari": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ce ai schimbat — o linie scurtă per modificare.",
                },
            },
            "required": ["source", "modificari"],
        },
    },
}


def _render_animation(envelope: dict) -> str:
    return str(envelope.get("source") or "")


def _parse_animation(raw: str, envelope: dict) -> dict:
    """Same tolerance as `_parse_text`, for the same reason: a model that
    answered with a fenced Python block instead of calling the tool has
    given something the sandbox can run, and `strip_code_fences` is
    already the function that unwraps it."""
    source, summary = "", []
    try:
        payload = _as_object(raw)
        source = _text_field(payload, "source", "code")
        summary = _summary(payload)
    except RefineError:
        pass
    source = python_sandbox.strip_code_fences(source or raw).strip()
    if not source:
        raise RefineError("Răspunsul nu conține cod.")
    return {"source": source, "summary": summary}


def _as_object(raw: str) -> dict:
    try:
        payload = extract_json(raw)
    except (ValueError, TypeError) as exc:
        raise RefineError(f"Răspunsul modelului nu este JSON valid ({exc}).") from exc
    if not isinstance(payload, dict):
        raise RefineError("Răspunsul modelului nu este un obiect JSON.")
    return payload


SPECS: Dict[str, RefineSpec] = {
    "prezentare": RefineSpec(
        kind="presentation",
        noun="prezentarea",
        tool=_DECK_TOOL,
        render=_render_deck,
        parse=_parse_deck,
        rules=(
            "- Trimite TOATE slide-urile, în ordine, și cele pe care nu le-ai schimbat. "
            "Un slide lipsă din răspuns este un slide șters.\n"
            "- Păstrează titlurile slide-urilor neschimbate dacă modificarea cerută nu e despre ele: "
            "după titlu se recunoaște ce slide era, deci un titlu rescris fără motiv pierde "
            "diagrama și poziționarea slide-ului.\n"
            "- Fiecare punct e o propoziție completă, cu termenul cheie între ** **."
        ),
    ),
    "quiz": RefineSpec(
        kind="quiz",
        noun="quiz-ul",
        tool=_QUIZ_TOOL,
        render=_render_quiz,
        parse=_parse_quiz,
        rules=(
            "- Trimite TOATE întrebările, în ordine, și cele pe care nu le-ai schimbat.\n"
            '- "correct_index" se numără de la 0 și trebuie să arate spre varianta corectă '
            "din lista pe care o trimiți tu.\n"
            "- Variantele greșite trebuie să fie plauzibile, nu absurde."
        ),
    ),
    "lectie": RefineSpec(
        kind="text",
        noun="lecția",
        tool=_TEXT_TOOL,
        render=_render_text,
        parse=_parse_text,
        rules=(
            "- Trimite textul ÎNTREG, nu doar paragraful schimbat.\n"
            "- Păstrează structura pe paragrafe scurte și, dacă există, secțiunea finală "
            "cu ce trebuie ținut minte."
        ),
    ),
    "poveste": RefineSpec(
        kind="text",
        noun="povestea",
        tool=_TEXT_TOOL,
        render=_render_text,
        parse=_parse_text,
        rules=(
            "- Trimite povestea ÎNTREAGĂ, nu doar partea schimbată.\n"
            "- Păstrează firul povestirii și numele personajelor, dacă nu s-a cerut altceva."
        ),
    ),
    "animatie": RefineSpec(
        kind="animation",
        noun="animația",
        tool=_ANIMATION_TOOL,
        render=_render_animation,
        parse=_parse_animation,
        rules=(
            "- Trimite scriptul ÎNTREG, gata de rulat.\n"
            "- Folosește numai matplotlib și biblioteca standard; scriptul trebuie să salveze "
            'rezultatul în fișierul "animation.gif" (writer="pillow").\n'
            "- Fără citiri sau scrieri de alte fișiere, fără rețea, fără import de module "
            "în afara matplotlib/numpy/math/random."
        ),
    ),
}


def spec(skill_id: str) -> Optional[RefineSpec]:
    return SPECS.get(skill_id)


def user_prompt(
    refine_spec: RefineSpec,
    envelope: dict,
    instruction: str,
    history: Optional[List[str]] = None,
    topic: str = "",
) -> str:
    """The follow-up prompt: the material as it stands, what was asked
    before, and what is being asked now — in that order, because the last
    thing in a prompt is the thing a model weights most."""
    asked_before = ""
    earlier = [" ".join(str(item).split()) for item in (history or []) if str(item).strip()]
    if earlier:
        lines = "\n".join(f"- {item}" for item in earlier[-HISTORY_LIMIT:])
        asked_before = (
            "\nCe s-a cerut deja, la modificările anterioare (nu le anula, "
            f"materialul de mai sus le include deja):\n{lines}\n"
        )
    about = f' despre „{topic}”' if topic else ""
    return (
        f"Mai jos este {refine_spec.noun}{about}, exact cum arată acum. "
        "Nu o lua de la zero: modifică-o doar cât cere profesorul, și trimite-o înapoi întreagă.\n\n"
        f"=== MATERIALUL ACTUAL ===\n{refine_spec.render(envelope)}\n=== SFÂRȘIT ===\n"
        f"{asked_before}\n"
        f"CE CERE PROFESORUL ACUM:\n{instruction.strip()}\n\n"
        "Reguli:\n"
        f"{refine_spec.rules}\n"
        "- Nu schimba nimic ce nu ți s-a cerut.\n"
        '- În "modificari" scrie, pe scurt și în română, ce ai schimbat efectiv '
        "(ex: „slide 3: am înlocuit exemplul cu unul cu bani”). Dacă nu ai schimbat nimic, "
        "spune de ce."
    )
