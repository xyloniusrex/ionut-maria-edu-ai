GRADE_LABELS = {
    0: "clasa pregătitoare (5-6 ani)",
    1: "clasa I (6-7 ani)",
    2: "clasa a II-a (7-8 ani)",
    3: "clasa a III-a (8-9 ani)",
    4: "clasa a IV-a (9-10 ani)",
}


def grade_label(grade: int) -> str:
    return GRADE_LABELS.get(grade, "ciclul primar")


def base_system_prompt(grade: int) -> str:
    label = grade_label(grade)
    return (
        f"Ești un asistent educațional pentru elevi din {label} din România. "
        "Scrii exclusiv în limba română, corect gramatical, cu propoziții scurte, "
        "cuvinte simple și un ton cald, prietenos și încurajator, potrivit vârstei. "
        "Explicațiile trebuie să fie corecte din punct de vedere științific, "
        "fără conținut violent, înfricoșător, trist sau nepotrivit copiilor. "
        "Folosește exemple din viața de zi cu zi a copiilor din România "
        "(familie, școală, natură, animale, jocuri)."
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
# invariant above, which every skill goes through but none can override.
