"""The three per-generation writing options the teacher picks before
pressing "Generează": tone, length and level of detail.

Deliberately a harness-level concern, not a per-skill one: every skill's
output is prose written for a child, so all three apply to lecție, poveste,
quiz, prezentare and animație alike, and they are layered into the system
prompt in exactly one place (`prompts.with_style_options`) next to the
safety/pedagogy base prompt — a skill can no more override the requested
tone than it can override the safety rules.

Each choice carries the Romanian sentence appended to the prompt, so the
option list the UI renders and the instruction the model receives can
never drift apart. The teacher's saved defaults live in the "pedagogy"
settings section (`default_tone`/`default_length`/`default_detail`); a
request may override them for one generation without changing them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from . import settings_store


@dataclass(frozen=True)
class Choice:
    value: str
    label: str
    instruction: str


@dataclass(frozen=True)
class Group:
    key: str  # also the GenerateRequest field name and the "default_<key>" settings key
    label: str
    hint: str
    # In the order the picker shows them (scurt -> mediu -> lung), which is
    # not the same as which one is the default.
    choices: List[Choice]
    default: str

    def get(self, value: Optional[str]) -> Choice:
        """The named choice, or this group's default for anything unknown —
        total by construction, so no caller has to handle a bad value."""
        for choice in self.choices:
            if choice.value == value:
                return choice
        return next(c for c in self.choices if c.value == self.default)

    def manifest(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "hint": self.hint,
            "default": self.default,
            "choices": [{"value": c.value, "label": c.label} for c in self.choices],
        }


GROUPS: List[Group] = [
    Group(
        key="tone",
        label="Ton",
        hint="Cum sună textul: cald și prietenos, jucăuș, ca o poveste, calm și clar, sau entuziast.",
        choices=[
            Choice(
                "prietenos",
                "Prietenos",
                "Scrie pe un ton cald, prietenos și încurajator, ca o învățătoare care explică blând.",
            ),
            Choice(
                "jucaus",
                "Jucăuș",
                "Scrie pe un ton jucăuș și vesel, cu exclamații scurte și comparații amuzante, "
                "fără să devină neserios sau să distragă de la conținut.",
            ),
            Choice(
                "povestitor",
                "Povestitor",
                "Scrie ca un povestitor: leagă ideile într-un fir narativ, cu personaje sau situații "
                "concrete în care copilul se poate imagina.",
            ),
            Choice(
                "calm",
                "Calm și clar",
                "Scrie pe un ton calm, neutru și foarte clar, fără exclamații și fără figuri de stil — "
                "doar explicații simple, una după alta.",
            ),
            Choice(
                "entuziast",
                "Entuziast",
                "Scrie cu entuziasm vizibil pentru subiect, arătând de ce e fascinant, "
                "fără exagerări și fără să promită mai mult decât explici.",
            ),
        ],
        default="prietenos",
    ),
    Group(
        key="length",
        label="Lungime",
        hint="Cât de mult text: scurt pentru recapitulări, lung pentru o lecție completă.",
        choices=[
            Choice(
                "scurt",
                "Scurt",
                "Ține textul scurt: propoziții de maximum 10-12 cuvinte, doar ideile esențiale, "
                "fără digresiuni și fără repetări.",
            ),
            Choice(
                "mediu",
                "Mediu",
                "Lungime moderată: fiecare idee într-o propoziție completă, fără text de umplutură.",
            ),
            Choice(
                "lung",
                "Lung",
                "Scrie mai pe larg: fiecare idee explicată în 2-3 propoziții, cu exemple și "
                "reformulări care ajută înțelegerea.",
            ),
        ],
        default="mediu",
    ),
    Group(
        key="detail",
        label="Nivel de detaliu",
        hint="Cât de adânc intri: simplu (doar ce e esențial) sau detaliat (termeni, cifre, exemple).",
        choices=[
            Choice(
                "simplu",
                "Simplu",
                "Rămâi la strictul necesar: o singură idee nouă pe rând, cuvinte foarte simple, "
                "fără termeni tehnici și fără cifre pe care copilul nu le-ar putea verifica singur.",
            ),
            Choice(
                "echilibrat",
                "Echilibrat",
                "Nivel de detaliu echilibrat: explică fiecare noțiune nouă, dar nu intra în excepții "
                "sau cazuri speciale.",
            ),
            Choice(
                "detaliat",
                "Detaliat",
                "Intră în detalii: folosește termenii corecți din materie (explicați pe loc, simplu), "
                "cifre și exemple concrete, și arată legătura dintre idei.",
            ),
        ],
        default="echilibrat",
    ),
]

_BY_KEY: Dict[str, Group] = {g.key: g for g in GROUPS}


def manifest() -> dict:
    """What the UI needs to render the three pickers: the groups, and the
    teacher's saved defaults for them."""
    return {"groups": [g.manifest() for g in GROUPS], "defaults": stored_defaults()}


def stored_defaults() -> Dict[str, str]:
    """The teacher's saved defaults (settings -> pedagogy), falling back to
    each group's own default for anything unset or no longer valid."""
    pedagogy = settings_store.get_section("pedagogy")
    return {g.key: g.get(pedagogy.get(f"default_{g.key}")).value for g in GROUPS}


def resolve(
    requested: Dict[str, Optional[str]],
    subject_defaults: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """Turns whatever the request carried into one valid value per group,
    in order of how specific the source is:

        what the request asked for
          -> this subject's own override (Settings -> Materii)
            -> the teacher's saved default (Settings -> Pedagogie)
              -> the group's code default

    Every step is validated by `Group.get`, so an unknown value at any
    level falls through to the next rather than failing the generation.
    The subject layer sits in the middle deliberately: a teacher who set
    "povestitor" for Limba română still gets whatever they picked in the
    sidebar for one particular lesson, without that choice becoming the
    new default for the subject."""
    defaults = stored_defaults()
    subject_defaults = subject_defaults or {}
    resolved: Dict[str, str] = {}
    for group in GROUPS:
        value = requested.get(group.key) or subject_defaults.get(group.key)
        resolved[group.key] = group.get(value).value if value else defaults[group.key]
    return resolved


def instructions(resolved: Dict[str, str]) -> str:
    """The prompt block for a resolved selection — one labeled line per
    group, so a model that ignores one still gets the others clearly."""
    lines = []
    for group in GROUPS:
        choice = group.get(resolved.get(group.key))
        lines.append(f"- {group.label}: {choice.instruction}")
    return "\n".join(lines)


def is_default_key(key: str) -> bool:
    """Whether `key` is one of the "default_<group>" keys this module owns
    inside the pedagogy settings section."""
    return key.startswith("default_") and key[len("default_") :] in _BY_KEY


def coerce_default(key: str, value) -> str:
    """Validates a stored default coming in from the API, so the pedagogy
    section can never hold a tone/length/detail the UI has no option for."""
    group = _BY_KEY[key[len("default_") :]]
    return group.get(value if isinstance(value, str) else None).value
