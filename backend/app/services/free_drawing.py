"""Free-form illustrations: a model writes the matplotlib code itself, for
the things no fixed template can draw.

`diagram_templates.py` covers the *shapes* of content a slide can have (a
comparison, a sequence of steps, a set of parts, one calculation, a map of
Romania) and draws them deterministically — a model only ever fills in
short text and numbers there. That is still the right default, because the
drawing quality never depends on the model's coding ability.

But a lot of primary-school material wants a picture of the *thing itself*:
the parts of a plant, a right-angled triangle with its sides marked, the
Sun-Earth-Moon layout, a thermometer, a clock face at half past three. No
fixed template will ever cover that set, so this module takes the other
trade-off: a second narrow call asks the model for a short matplotlib
script, which runs in exactly the same sandbox the `animatie` skill's
model-written code already runs in (`python_sandbox.run_image_code`:
unprivileged user, AST denylist, CPU/memory/output caps, throwaway
directory). One retry is allowed, with the sandbox's own error fed back,
since the common failure is a small fixable one (a bad kwarg, a missing
import).

This is a different trust level from a filled-in template, so it is a
setting the teacher can turn off (settings -> "Desene libere",
`settings_store.free_drawing_enabled`), and like every other illustration
path it is entirely best-effort: nothing here raises, and a failure just
means that slide or text gets no picture.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from . import agents, python_sandbox
from .agents import AgentError
from .json_extract import extract_json
from .python_sandbox import SandboxError

logger = logging.getLogger(__name__)

# Which model writes the code, how hot, and how many tokens it gets are no
# longer constants here: they are the "free_drawer" agent role (see
# `agents.py`), so the teacher can repoint or disable this one subagent
# from Settings without touching the rest of the drawing stack. The old
# default — Nemotron 3 Ultra, for its reliability on bounded structured
# output — is that role's default.
ROLE = "free_drawer"

MAX_ATTEMPTS = 2
FIGURE_INCHES = (7.2, 5.0)
DPI = 150

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "trimite_desen",
        "description": "Trimite codul Python (matplotlib) care desenează ilustrația cerută.",
        "parameters": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Scriptul Python complet, care salvează output.png.",
                }
            },
            "required": ["code"],
        },
    },
}

_SYSTEM = (
    "Ești un programator care desenează ilustrații didactice simple cu matplotlib. "
    "Răspunzi STRICT apelând funcția dată, cu un singur script Python complet, fără explicații."
)

# Everything the sandbox enforces anyway (see python_sandbox), restated as
# instructions: a script that obeys these simply runs, instead of being
# rejected or failing and burning the single retry.
_RULES = f"""Reguli tehnice OBLIGATORII pentru cod:
- Folosește DOAR: matplotlib (matplotlib.pyplot, matplotlib.patches, matplotlib.lines), numpy, math, random.
- Este INTERZIS: os, sys, pathlib, subprocess, socket, requests, urllib, open(), eval(), exec(), plt.show().
- Nu citești și nu descarci NIMIC din exterior: nicio imagine, niciun fișier, nicio adresă de internet.
  Tot desenul este construit din forme matplotlib (Circle, Rectangle, Polygon, Wedge, FancyArrow, plot, fill, text).
- Prima linie: import matplotlib ; apoi matplotlib.use("Agg").
- Creează figura cu fig, ax = plt.subplots(figsize={FIGURE_INCHES}, dpi={DPI}).
- Ultima linie: fig.savefig("output.png", dpi={DPI}, bbox_inches="tight", facecolor=fig.get_facecolor())
- Fundal alb, ax.set_axis_off() dacă nu desenezi un grafic cu axe reale, și ax.set_aspect("equal") pentru desene geometrice.
- Nu folosi emoji în text (se afișează ca pătrate goale în acest mediu) — folosește forme și etichete scrise.
- Textul din desen: în limba română, scurt (cel mult 3-4 cuvinte per etichetă), lizibil (fontsize 11-16).
- Etichetează fiecare element O SINGURĂ DATĂ: dacă desenul are mai multe exemplare ale aceluiași lucru
  (două frunze, trei roți), pui o singură etichetă, cu o singură săgeată, spre unul dintre ele.
- Cel mult 8 etichete în total, și niciuna peste alta sau peste desen: lasă spațiu liber în jurul figurii
  (ax.set_xlim / ax.set_ylim mai largi decât desenul) și pune etichetele în acel spațiu.
- Codul rulează o singură dată, fără interacțiune, în maximum 15 secunde. Maximum 120 de linii."""


def _prompt(description: str, colors: dict, feedback: Optional[str] = None) -> str:
    parts = [
        "Desenează o ilustrație didactică simplă, clară, pentru elevi din clasele primare, "
        "care arată exact lucrul descris mai jos. Nu desena un grafic abstract dacă subiectul "
        "cere imaginea obiectului în sine (ex: părțile unei plante, un triunghi cu laturile "
        "marcate, Soarele și planetele, un ceas, un termometru).",
        "",
        f"Ce trebuie desenat:\n{description}",
        "",
        "Paleta (folosește aceste culori, pe fundal alb):",
        f"- culoare principală: {colors.get('primary', '#3F37C9')}",
        f"- culoare accent: {colors.get('accent', '#FFB800')}",
        f"- culoare text: {colors.get('dark', '#1A1A2E')}",
        "",
        _RULES,
    ]
    if feedback:
        parts += [
            "",
            "Încercarea anterioară a eșuat. Corectează EXACT această problemă și trimite "
            "scriptul complet din nou:",
            feedback,
        ]
    return "\n".join(parts)


async def _ask_for_code(
    description: str,
    colors: dict,
    feedback: Optional[str],
    trace: agents.Trace,
    main_model: str,
) -> str:
    raw = await agents.call(
        ROLE,
        _SYSTEM,
        _prompt(description, colors, feedback),
        main_model=main_model,
        tool=TOOL_SCHEMA,
        trace=trace,
        step="free_draw",
        # One attempt per round-trip: the retry loop in `draw` is the
        # better one, because it feeds the sandbox's own error message
        # back into the next prompt instead of simply asking again.
        attempts=1,
    )
    try:
        return str(extract_json(raw).get("code") or "")
    except ValueError:
        # Free-text fallback for a model without tool support: the reply is
        # either bare code or a fenced block, and the sandbox strips fences.
        return raw


async def draw(
    description: str,
    colors: dict,
    *,
    trace: agents.Trace = agents.NULL_TRACE,
    main_model: str = "",
) -> Optional[bytes]:
    """Returns the PNG bytes of a model-drawn illustration of
    `description`, or None if the model wouldn't produce usable code within
    `MAX_ATTEMPTS`. Never raises."""
    if not agents.resolve(ROLE, main_model).enabled:
        return None
    feedback: Optional[str] = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            code = await _ask_for_code(description, colors, feedback, trace, main_model)
        except AgentError:
            logger.warning("free drawing call failed", exc_info=True)
            return None
        if not code.strip():
            return None
        try:
            return await asyncio.to_thread(python_sandbox.run_image_code, code)
        except SandboxError as exc:
            # The sandbox's message already names the cause (forbidden
            # import, syntax error, traceback tail), which is exactly what
            # the retry needs to hear.
            feedback = str(exc)[-1200:]
            logger.info("free drawing attempt %d failed: %s", attempt + 1, feedback)
    return None
