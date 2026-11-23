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


def lesson_prompt(grade: int, subject: str, topic: str) -> str:
    return (
        f"Scrie o explicație scurtă (150-250 de cuvinte) pentru subiectul "
        f'"{topic}" din materia "{subject}", potrivită pentru {grade_label(grade)}. '
        "Împarte textul în paragrafe scurte. La final, adaugă o secțiune "
        '"Să ținem minte:" cu 2-3 puncte esențiale, și o întrebare de reflecție '
        "pentru elev."
    )


def story_prompt(grade: int, subject: str, topic: str) -> str:
    return (
        f'Scrie o poveste scurtă și prietenoasă (200-350 de cuvinte) care învață '
        f'un copil din {grade_label(grade)} despre "{topic}" (materia "{subject}"). '
        "Folosește personaje simpatice (copii, animale sau obiecte vorbitoare). "
        "Povestea trebuie să aibă un început, o întâmplare și o concluzie clară "
        "care explică ideea educativă. Nu folosi violență sau momente triste."
    )


def quiz_prompt(grade: int, subject: str, topic: str) -> str:
    return (
        f'Creează un quiz cu 5 întrebări cu răspunsuri multiple despre "{topic}" '
        f'(materia "{subject}") pentru {grade_label(grade)}. '
        "Răspunde STRICT cu JSON valid, fără text explicativ înainte sau după, "
        "exact în acest format:\n"
        "{\n"
        '  "title": "Titlul quizului",\n'
        '  "questions": [\n'
        "    {\n"
        '      "question": "Textul întrebării",\n'
        '      "options": ["opțiune A", "opțiune B", "opțiune C"],\n'
        '      "correct_index": 0,\n'
        '      "explanation": "De ce este corect răspunsul, pe scurt"\n'
        "    }\n"
        "  ]\n"
        "}"
    )


def presentation_prompt(grade: int, subject: str, topic: str) -> str:
    return (
        f'Creează structura unei prezentări PowerPoint educaționale despre "{topic}" '
        f'(materia "{subject}") pentru {grade_label(grade)}, cu 5-7 slide-uri. '
        "Răspunde STRICT cu JSON valid, fără text explicativ înainte sau după, "
        "exact în acest format:\n"
        "{\n"
        '  "title": "Titlul prezentării",\n'
        '  "subtitle": "Un subtitlu scurt și prietenos",\n'
        '  "slides": [\n'
        "    {\n"
        '      "heading": "Titlul slide-ului",\n'
        '      "bullets": ["idee scurtă 1", "idee scurtă 2", "idee scurtă 3"],\n'
        '      "notes": "O propoziție pe care profesorul o poate spune cu voce tare"\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "Fiecare bullet trebuie să fie scurt (sub 12 cuvinte), potrivit vârstei."
    )


def animation_prompt(grade: int, subject: str, topic: str) -> str:
    return (
        "Scrie cod Python care generează o animație educațională scurtă, folosind "
        f'DOAR matplotlib (și numpy/math dacă e nevoie), care explică vizual "{topic}" '
        f'(materia "{subject}") pentru un elev din {grade_label(grade)}. '
        "Cerințe stricte, obligatorii:\n"
        '- Folosește matplotlib.animation.FuncAnimation și salvează rezultatul '
        'EXACT în fișierul "output.gif" din directorul curent, cu '
        '`ani.save("output.gif", writer="pillow", fps=10)` (sau fps similar).\n'
        "- Maximum 60 de cadre și maximum 8 secunde de animație, pentru ca "
        "generarea să fie rapidă.\n"
        "- Forme simple (cercuri, linii, dreptunghiuri, text) cu culori vii, "
        "potrivite copiilor, și text scurt AFIȘAT ÎN IMAGINE, în limba română.\n"
        "- NU citește și NU scrie niciun alt fișier în afară de output.gif. "
        "NU importă și NU folosește os, sys, subprocess, socket, requests, "
        "urllib, ctypes sau orice modul de rețea/fișiere/procese. NU accesează "
        "internetul. NU folosește input().\n"
        "- Codul rulează într-un sandbox izolat, fără acces la rețea sau la alte "
        "fișiere — orice tentativă de a ieși din aceste limite va face animația "
        "să eșueze.\n"
        "Răspunde STRICT doar cu codul Python complet, fără explicații, fără "
        "blocuri de cod markdown (nu folosi ```)."
    )
