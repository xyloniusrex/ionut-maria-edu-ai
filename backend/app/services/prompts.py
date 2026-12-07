GRADE_LABELS = {
    0: "clasa pregătitoare (5-6 ani)",
    1: "clasa I (6-7 ani)",
    2: "clasa a II-a (7-8 ani)",
    3: "clasa a III-a (8-9 ani)",
    4: "clasa a IV-a (9-10 ani)",
}


def grade_label(grade: int) -> str:
    return GRADE_LABELS.get(grade, "ciclul primar")


def base_system_prompt(grade: int, *, allows_foreign_language: bool = False) -> str:
    """The harness-level invariant every single model call goes through.

    `allows_foreign_language` is the one dial a subject profile may turn
    here, and only a foreign-language subject sets it (see
    `subjects.SubjectProfile.allows_foreign_language`): a "Limba engleză"
    lesson cannot be written *exclusively* in Romanian, since the words
    being taught are the point. Everything else about this prompt — the
    age framing, the simple vocabulary, the safety rules — is identical
    for every subject, every skill and every agent, and nothing in
    settings can reach it."""
    label = grade_label(grade)
    language = (
        "Explicațiile, titlurile și instrucțiunile le scrii în limba română; "
        "doar cuvintele și expresiile predate sunt în limba străină studiată, "
        "însoțite mereu de traducere. Scrii "
        if allows_foreign_language
        else "Scrii exclusiv în limba română, "
    )
    return (
        f"Ești un asistent educațional pentru elevi din {label} din România. "
        + language
        + "corect gramatical, cu propoziții scurte, "
        "cuvinte simple și un ton cald, prietenos și încurajator, potrivit vârstei. "
        "Explicațiile trebuie să fie corecte din punct de vedere științific, "
        "fără conținut violent, înfricoșător, trist sau nepotrivit copiilor. "
        "Folosește exemple din viața de zi cu zi a copiilor din România "
        "(familie, școală, natură, animale, jocuri)."
    )


def with_subject_profile(system_prompt: str, subject_block: str) -> str:
    """Layer the subject's own rules (see `subjects.ResolvedSubject.
    prompt_block`) on top of the base prompt.

    Second in the chain, right after the base and before the teacher's
    per-generation choices, because a subject's rules are facts about the
    material ("a maths idea contains a number", "name the real place on
    the map") while tone/length/detail are preferences about how to say
    it — and a preference should never be read as permission to drop a
    subject rule."""
    if not subject_block.strip():
        return system_prompt
    return (
        f"{system_prompt}\n\n"
        "Reguli ale materiei (respectă-le pe toate, fără să încalci regulile de mai sus):\n"
        f"{subject_block.strip()}"
    )


def with_memories(system_prompt: str, memories_block: str) -> str:
    """Layer the teacher's saved memories (see `memories.py`) on top.

    Last in the chain: these are the most specific things known about
    *this* class ("24 de elevi, 3 cu CES", "nu folosi exemple cu animale
    de companie"), so when a memory and a general preference pull in
    different directions the memory should win. It still cannot reach the
    base prompt's safety rules — nothing can."""
    if not memories_block.strip():
        return system_prompt
    return (
        f"{system_prompt}\n\n"
        "Lucruri de ținut minte despre această clasă (salvate de profesor, respectă-le "
        "la fiecare material):\n"
        f"{memories_block.strip()}"
    )


def with_style_options(system_prompt: str, instructions: str) -> str:
    """Layer the teacher's per-generation tone/length/detail choices (see
    `style_options.py`) on top of the safety/pedagogy base prompt. Like
    `with_custom_style` this only ever extends the base prompt — a chosen
    tone cannot loosen the age-appropriateness or safety rules."""
    if not instructions.strip():
        return system_prompt
    return (
        f"{system_prompt}\n\n"
        "Cum trebuie scris materialul de data aceasta (respectă toate cele trei, "
        "fără să încalci regulile de mai sus):\n"
        f"{instructions.strip()}"
    )


def with_custom_style(system_prompt: str, custom_system_prompt: str | None) -> str:
    """Layer a teacher-provided style prompt on top of the safety/pedagogy
    base prompt — never replace the base prompt, only extend it, so the
    language/age-appropriateness/safety rules always still apply.
    """
    if not custom_system_prompt or not custom_system_prompt.strip():
        return system_prompt
    return (
        f"{system_prompt}\n\n"
        "Instrucțiuni suplimentare de stil, adăugate de profesor (respectă-le, "
        "dar nu încălca regulile de mai sus):\n"
        f"{custom_system_prompt.strip()}"
    )


# Per-content-type prompt builders live with their skill in `app/skills/`
# (one module per skill) — this module only holds the harness-level
# invariants above, which every skill (and every subagent) goes through but
# none can override. The full chain, in order, assembled in exactly one
# place (`routers/generate.py:_system_prompt`):
#
#   base_system_prompt        the safety/pedagogy/age invariant
#   with_subject_profile      the subject's own rules and vocabulary
#   with_style_options        the three per-generation pickers
#   with_custom_style         the teacher's free-text style prompt
#   with_memories             the saved facts about this class
#
# Each step only ever *appends*, so a later layer can add context and
# shift emphasis but can never delete a rule an earlier one set — the
# base prompt in particular is unreachable from settings.
