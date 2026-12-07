"""Per-subject ("materie") profiles: everything the harness knows about how
one school subject has to be written, illustrated and structured.

A subject used to be a bare string the teacher typed into a dropdown,
carried into the prompt as `(materia "Matematică")` and nowhere else. That
is the weakest possible use of the single most informative thing about a
request: a maths slide, a Romanian-language slide and a geography slide
want different sentence shapes, different vocabulary, different kinds of
example, different diagrams and a different visual identity, and none of
that can be inferred from the topic text alone.

So each subject is a `SubjectProfile` carrying:

  - `writing_rules` — the subject's own prompt lines (how an idea is
    phrased in this subject, what counts as an explanation, what a
    "good" bullet looks like here). Layered into the system prompt by
    `prompts.with_subject_profile`, under the safety/pedagogy base and
    above nothing — a profile can tighten, never loosen.
  - `vocabulary` / `avoid` — the real terms of the subject the model
    should use (so a lesson says "termometru", "grade Celsius"), and the
    traps to stay away from (so a history lesson for 9-year-olds does not
    wander into battles and casualties).
  - `visual_templates` — which of `diagram_templates`' shapes actually
    make sense here, in preference order. A maths slide wants "equation";
    a geography slide wants "map"; a music slide wants neither, and
    offering them all is how a deck ends up with a bar chart comparing
    things that share no unit.
  - `slide_arc` — the default pedagogical sequence of slide roles the
    deck architect agent plans against (see `deck_pipeline.py`).
  - `motif` — the `pptx_theme` palette, chosen by subject rather than
    guessed from the title's keywords.
  - `grades` — which of classes 0-IV the subject exists in at all, so the
    picker can stop offering "Istorie" for clasa pregătitoare.

Every one of those fields is overridable per subject from Settings (see
`settings_store.SUBJECT_OVERRIDE_DEFAULTS` and `resolve`), which is what
"fine tune each subject" means in practice: the code ships a
defensible default for all twelve subjects, and the teacher can bend any
single one of them without touching the others — or add a free-typed
subject that falls back to the general profile.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from . import settings_store

# The diagram/illustration shapes a subject may be offered. Mirrors
# `diagram_templates._TEMPLATES` plus "free" (model-authored matplotlib,
# see `free_drawing.py`) — "none" is always available and never listed.
ALL_VISUAL_TEMPLATES: Tuple[str, ...] = ("bar_chart", "process", "parts", "equation", "map", "free")

VISUAL_LABELS: Dict[str, str] = {
    "bar_chart": "Grafic cu bare (comparații numerice)",
    "process": "Etape în ordine",
    "parts": "Părțile unui întreg",
    "equation": "Un calcul (adunare/scădere)",
    "map": "Harta României",
    "free": "Desen liber (desenat de model)",
}

# The pedagogical roles a planned slide (or lesson section) can have. The
# architect agent is asked to follow the subject's own arc instead of
# producing five interchangeable "about the topic" slides.
SLIDE_ROLE_LABELS: Dict[str, str] = {
    "intro": "Introducere — de ce contează subiectul",
    "concept": "Noțiunea explicată",
    "example": "Exemplu concret, din viața copilului",
    "compare": "Comparație / clasificare",
    "steps": "Pașii, în ordine",
    "practice": "Exercițiu sau întrebare pentru clasă",
    "story": "Scenă narativă",
    "vocabulary": "Cuvinte noi",
    "recap": "Recapitulare — ce ținem minte",
}


@dataclass(frozen=True)
class SubjectProfile:
    id: str
    label: str
    emoji: str
    motif: str  # a `pptx_theme.THEMES` motif id
    focus: str  # one line, shown in the UI under the picker
    keywords: Tuple[str, ...]  # for matching a free-typed subject name
    grades: Tuple[int, ...]  # classes 0-IV where this subject exists
    writing_rules: Tuple[str, ...]
    vocabulary: Tuple[str, ...]
    avoid: Tuple[str, ...]
    visual_templates: Tuple[str, ...]
    slide_arc: Tuple[str, ...]
    example_hint: str
    # True only for a foreign-language subject: the base prompt's "write
    # exclusively in Romanian" rule becomes "explain in Romanian, but the
    # words being taught are in the target language". Nothing else about
    # the base prompt bends for any profile.
    allows_foreign_language: bool = False

    def manifest(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "emoji": self.emoji,
            "motif": self.motif,
            "focus": self.focus,
            "grades": list(self.grades),
            "writing_rules": list(self.writing_rules),
            "vocabulary": list(self.vocabulary),
            "avoid": list(self.avoid),
            "visual_templates": list(self.visual_templates),
            "slide_arc": list(self.slide_arc),
            "example_hint": self.example_hint,
            "allows_foreign_language": self.allows_foreign_language,
        }


PROFILES: List[SubjectProfile] = [
    SubjectProfile(
        id="matematica",
        label="Matematică",
        emoji="🔢",
        motif="matematica",
        focus="Numere, calcule și forme — cu cifre concrete în fiecare idee.",
        keywords=("matemat", "numar", "numer", "calcul", "aritmet", "geometri", "fractii", "explorarea mediului"),
        grades=(0, 1, 2, 3, 4),
        writing_rules=(
            "Fiecare idee conține cel puțin un număr sau un calcul scris explicit (ex: „7 + 5 = 12”), "
            "nu doar descrierea unei operații.",
            "Numerele rămân în intervalul pe care clasa îl cunoaște: 0-10 la pregătitoare, 0-100 la clasa I-II, "
            "0-1000 la clasa III-IV. Nu folosi numere mai mari ca să pară impresionant.",
            "Verifică de două ori fiecare rezultat scris: un calcul greșit într-un material de matematică este "
            "cea mai gravă eroare posibilă aici.",
            "Explică procedeul pas cu pas („numărăm mai departe de la 7: 8, 9, 10, 11, 12”), nu doar rezultatul.",
        ),
        vocabulary=(
            "sumă", "diferență", "termen", "descăzut", "scăzător", "rest", "dublu", "jumătate",
            "zeci", "unități", "sută", "figură geometrică", "latură", "vârf", "pătrat", "dreptunghi",
            "triunghi", "cerc", "mai mare", "mai mic", "egal",
        ),
        avoid=("algebră", "necunoscută x", "ecuație de gradul I", "procente", "radical", "funcție"),
        visual_templates=("equation", "bar_chart", "parts", "process"),
        slide_arc=("intro", "concept", "example", "practice", "recap"),
        example_hint="exemple cu obiecte numărabile din clasă sau de acasă (creioane, mere, bile, bănuți)",
    ),
    SubjectProfile(
        id="romana",
        label="Limba și literatura română",
        emoji="📚",
        motif="romana",
        focus="Citire, scriere, cuvinte și povești — cu exemple de propoziții.",
        keywords=("limba roman", "comunicare in limba", "liter", "gramatic", "citire", "scriere", "alfabet", "lectur"),
        grades=(0, 1, 2, 3, 4),
        writing_rules=(
            "Dă întotdeauna exemple de cuvinte sau propoziții reale, scrise între ghilimele — o regulă de limbă "
            "fără exemplu nu se înțelege la această vârstă.",
            "Când explici o regulă de scriere, arată și forma greșită alături de cea corectă, marcând clar care "
            "este corectă.",
            "Folosește diacriticele corect, mereu (ă, â, î, ș, ț): materialul este el însuși modelul de scriere "
            "pe care copilul îl copiază.",
            "Nu analiza gramatical mai adânc decât programa clasei: la clasele 0-II vorbim despre „cuvinte care "
            "arată ființe/lucruri”, nu despre „substantiv comun, genul neutru”.",
        ),
        vocabulary=(
            "literă", "silabă", "cuvânt", "propoziție", "vocală", "consoană", "titlu", "autor",
            "personaj", "rimă", "strofă", "vers", "poezie", "poveste", "sens", "semnul întrebării",
        ),
        avoid=("predicat nominal", "subordonată", "diateză", "mod conjunctiv", "analiză morfosintactică"),
        visual_templates=("parts", "process", "free"),
        slide_arc=("intro", "concept", "example", "vocabulary", "practice", "recap"),
        example_hint="exemple de propoziții scurte despre familie, școală, joacă sau animale",
    ),
    SubjectProfile(
        id="stiinte",
        label="Științe ale naturii",
        emoji="🔬",
        motif="stiinte",
        focus="Plante, animale, corpul omenesc, apa, aerul, vremea — cu observații.",
        keywords=("stiint", "natura", "animal", "plant", "corpul", "aer", "apa", "vreme", "mediu", "biologi", "fizic"),
        grades=(0, 1, 2, 3, 4),
        writing_rules=(
            "Pornește de la ceva ce copilul poate observa singur (o frunză, un pahar cu apă, umbra la amiază) "
            "și abia apoi numește fenomenul.",
            "Folosește termenii științifici corecți, dar explică-i pe loc, în aceeași propoziție "
            "(ex: „evaporarea — adică apa care se ridică în aer ca abur”).",
            "Nu afirma cifre pe care nu le poți susține (temperaturi, distanțe, durate) decât dacă sunt "
            "valori rotunde, larg cunoscute și corecte.",
            "Nu prezenta ca sigur ceva care e doar probabil, și nu simplifica până la a fi greșit "
            "(„plantele mănâncă pământ” este greșit, nu simplificat).",
        ),
        vocabulary=(
            "rădăcină", "tulpină", "frunză", "floare", "fruct", "sămânță", "mamifer", "pasăre",
            "insectă", "mediu de viață", "evaporare", "condensare", "precipitații", "ciclul apei",
            "organ", "simț", "energie", "lumină", "căldură", "temperatură", "grade Celsius",
        ),
        avoid=("ADN", "fotosinteză la nivel molecular", "atom", "moleculă", "evoluție", "formule chimice"),
        visual_templates=("process", "parts", "free", "bar_chart"),
        slide_arc=("intro", "concept", "steps", "example", "recap"),
        example_hint="exemple de observat în curtea școlii, în parc, în bucătărie sau la fereastră",
    ),
    SubjectProfile(
        id="istorie",
        label="Istorie",
        emoji="🏛️",
        motif="istorie",
        focus="Oameni, locuri și întâmplări din trecutul României — povestite blând.",
        keywords=("istorie", "istoric", "trecut", "daci", "domnitor", "voievod", "stefan cel mare", "mihai viteazul"),
        grades=(3, 4),
        writing_rules=(
            "Spune întâi CÂND s-a întâmplat, într-un reper pe care copilul îl poate înțelege "
            "(„acum foarte mult timp, când bunicii bunicilor noștri nu erau încă născuți”), nu doar anul.",
            "Războaiele, bătăliile și morții se menționează doar cât e strict necesar, fără descrieri de violență, "
            "fără cifre de victime și fără detalii înfricoșătoare.",
            "Nu inventa citate, date exacte sau detalii de culoare: dacă un detaliu nu e sigur, scrie ideea fără el.",
            "Arată cum trăiau oamenii obișnuiți (ce mâncau, cum se îmbrăcau, ce munceau, cum învățau copiii), "
            "nu doar ce au făcut conducătorii.",
        ),
        vocabulary=(
            "trecut", "urme din trecut", "muzeu", "cetate", "castel", "domnitor", "voievod", "obicei",
            "meșteșug", "unelte", "an", "secol", "strămoși", "legendă", "document",
        ),
        avoid=("masacru", "tortură", "execuție", "număr de morți", "dictatură", "politică de partid"),
        visual_templates=("process", "map", "parts", "free"),
        slide_arc=("intro", "story", "concept", "example", "recap"),
        example_hint="comparații cu viața de azi a copilului („atunci nu existau becuri, ci lumânări”)",
    ),
    SubjectProfile(
        id="geografie",
        label="Geografie",
        emoji="🗺️",
        motif="geografie",
        focus="România pe hartă: forme de relief, ape, orașe, vreme.",
        keywords=("geografie", "harta", "munte", "deal", "campie", "relief", "clima", "rau", "judet", "oras"),
        grades=(3, 4),
        writing_rules=(
            "Leagă fiecare noțiune de un loc real din România, numit explicit (Carpații, Dunărea, Marea Neagră, "
            "Bucureștiul) — geografia fără locuri concrete nu se ține minte.",
            "Spune și UNDE se află locul față de altceva cunoscut („la sud de munți”, „pe malul Dunării”).",
            "Nu inventa altitudini, lungimi de râuri sau populații: folosește doar valori rotunde și corecte, "
            "sau niciuna.",
            "Numele proprii se scriu corect și complet, cu diacritice.",
        ),
        vocabulary=(
            "munte", "deal", "câmpie", "podiș", "deltă", "râu", "fluviu", "lac", "mare", "relief",
            "punct cardinal", "nord", "sud", "est", "vest", "hartă", "legendă a hărții", "județ", "capitală",
        ),
        avoid=("coordonate geografice", "scara hărții în detaliu", "plăci tectonice", "statistici de populație"),
        visual_templates=("map", "parts", "bar_chart", "process"),
        slide_arc=("intro", "concept", "compare", "example", "recap"),
        example_hint="exemple cu locuri din România pe care copilul le-ar putea vizita",
    ),
    SubjectProfile(
        id="civica",
        label="Educație civică",
        emoji="🤝",
        motif="general",
        focus="Reguli, drepturi, respect și viață în grup — cu situații din clasă.",
        keywords=("civic", "cetatean", "drepturi", "reguli", "societate", "comunitate"),
        grades=(3, 4),
        writing_rules=(
            "Pornește de la o situație concretă din clasă, din familie sau din cartier, și abia apoi numește "
            "valoarea sau regula.",
            "Prezintă regulile ca lucruri care protejează pe toată lumea, nu ca interdicții sau pedepse.",
            "Nu folosi exemple care arată cu degetul un copil anume, un grup, o etnie, o religie sau o familie.",
            "Nu intra în politică, partide, alegeri sau dispute de actualitate.",
        ),
        vocabulary=(
            "regulă", "drept", "responsabilitate", "respect", "prietenie", "ajutor", "grup",
            "familie", "comunitate", "vecin", "dialog", "înțelegere", "corect", "nedrept",
        ),
        avoid=("partid", "alegeri", "lege penală", "amendă", "pedeapsă", "conflict etnic"),
        visual_templates=("parts", "process", "free"),
        slide_arc=("intro", "example", "concept", "practice", "recap"),
        example_hint="situații din pauză, de la masă în familie sau din joaca de pe stradă",
    ),
    SubjectProfile(
        id="dezvoltare",
        label="Dezvoltare personală",
        emoji="🌱",
        motif="general",
        focus="Emoții, obiceiuri bune, igienă, siguranță, învățat împreună.",
        keywords=("dezvoltare personala", "emoti", "igiena", "siguranta", "obicei", "consiliere"),
        grades=(0, 1, 2),
        writing_rules=(
            "Vorbește la persoana a doua, cald și direct („când te superi, poți să...”), ca o discuție, "
            "nu ca o lecție predată.",
            "Numește emoțiile cu numele lor și arată că toate sunt normale; dă mereu un pas concret, mic, "
            "pe care copilul îl poate face.",
            "Nu folosi niciodată frica drept argument („dacă nu faci asta, se întâmplă ceva rău”).",
            "Nu da sfaturi medicale, și nu descrie situații de pericol în detaliu.",
        ),
        vocabulary=(
            "bucurie", "tristețe", "teamă", "furie", "curaj", "răbdare", "prieten", "ajutor",
            "rutină", "program", "igienă", "spălat pe mâini", "somn", "mișcare", "mâncare sănătoasă",
        ),
        avoid=("boală gravă", "accident descris în detaliu", "diagnostic", "medicamente"),
        visual_templates=("process", "parts", "free"),
        slide_arc=("intro", "example", "steps", "practice", "recap"),
        example_hint="momente din ziua copilului: dimineața, pauza, temele, seara înainte de somn",
    ),
    SubjectProfile(
        id="muzica",
        label="Muzică și mișcare",
        emoji="🎵",
        motif="muzica",
        focus="Sunet, ritm, cântece și joc de mișcare — cu lucruri de făcut.",
        keywords=("muzic", "cantec", "ritm", "melodi", "instrument", "nota muzical", "dans"),
        grades=(0, 1, 2, 3, 4),
        writing_rules=(
            "Fiecare idee conține ceva de FĂCUT (de bătut din palme, de cântat, de mers în ritm), nu doar "
            "de citit: muzica se învață făcând.",
            "Descrie sunetul prin comparații pe care copilul le-a auzit („ca picăturile de ploaie”, "
            "„ca un tren care pornește încet”).",
            "Nu folosi notație muzicală complicată; la clasele mici vorbim despre sunete lungi/scurte, "
            "înalte/joase, tare/încet.",
            "Când menționezi un cântec, alege unul cunoscut în România sau descrie-l, fără a cita versuri lungi.",
        ),
        vocabulary=(
            "sunet", "ritm", "melodie", "tact", "pauză", "tare", "încet", "înalt", "jos",
            "cor", "solist", "instrument", "tobă", "fluier", "pian", "vioară", "mișcare", "pas de dans",
        ),
        avoid=("armonie funcțională", "tonalitate", "interval muzical", "solfegiu avansat"),
        visual_templates=("process", "parts", "free"),
        slide_arc=("intro", "concept", "practice", "example", "recap"),
        example_hint="jocuri de ritm cu palmele, cu picioarele sau cu obiecte din clasă",
    ),
    SubjectProfile(
        id="arte",
        label="Arte vizuale și abilități practice",
        emoji="🎨",
        motif="arte",
        focus="Culoare, formă, desen și lucru manual — pas cu pas.",
        keywords=("arte", "arta", "desen", "pictur", "culoare", "abilitati practice", "colaj", "modelaj"),
        grades=(0, 1, 2, 3, 4),
        writing_rules=(
            "Scrie ca o fișă de lucru: pașii în ordine, cu materialele numite exact, pe înțelesul copilului.",
            "Folosește doar materiale ieftine și sigure, care se găsesc în orice clasă (hârtie, creioane colorate, "
            "lipici, foarfecă cu capete rotunde, carton, plastilină).",
            "Nu cere unelte tăioase, surse de căldură, substanțe chimice sau materiale care se înghit.",
            "Lasă loc de variante proprii: spune ce poate schimba copilul după gustul lui.",
        ),
        vocabulary=(
            "culoare caldă", "culoare rece", "nuanță", "linie", "punct", "formă", "contur",
            "fundal", "pensulă", "acuarelă", "creion colorat", "colaj", "plastilină", "simetrie",
        ),
        avoid=("cutter", "pistol de lipici", "vopsea cu solvent", "sârmă ascuțită"),
        visual_templates=("process", "parts", "free"),
        slide_arc=("intro", "concept", "steps", "practice", "recap"),
        example_hint="lucrări simple de făcut în 20 de minute, cu ce există în ghiozdan",
    ),
    SubjectProfile(
        id="sport",
        label="Educație fizică și sport",
        emoji="⚽",
        motif="sport",
        focus="Mișcare, jocuri cu reguli, încălzire și fair-play.",
        keywords=("educatie fizica", "sport", "miscare", "joc de echipa", "gimnastic", "alergare"),
        grades=(0, 1, 2, 3, 4),
        writing_rules=(
            "Orice activitate începe cu încălzire și se termină cu liniștire — scrie-le explicit.",
            "Descrie exercițiul prin ce face corpul, simplu și la imperativ blând („stai drept, ridică brațele sus”), "
            "cu numărul de repetări potrivit vârstei.",
            "Nu propune exerciții cu greutăți, sărituri de la înălțime, contact dur sau competiție pe timp "
            "care pune presiune pe copil.",
            "Accentuează fair-play-ul și participarea, nu câștigul; nimeni nu e eliminat din joc.",
        ),
        vocabulary=(
            "încălzire", "exercițiu", "repetare", "echilibru", "coordonare", "viteză", "rezistență",
            "echipă", "regulă de joc", "fair-play", "minge", "sărituri", "alergare ușoară", "întindere",
        ),
        avoid=("antrenament de forță", "greutăți", "kilograme ridicate", "eliminare din joc"),
        visual_templates=("process", "parts", "free"),
        slide_arc=("intro", "steps", "practice", "example", "recap"),
        example_hint="jocuri care se pot face în sala de sport sau în curtea școlii, fără echipament special",
    ),
    SubjectProfile(
        id="engleza",
        label="Limba engleză",
        emoji="🇬🇧",
        motif="romana",
        focus="Cuvinte și expresii simple în engleză, explicate în română.",
        keywords=("engleza", "english", "limba moderna", "limba straina"),
        grades=(0, 1, 2, 3, 4),
        writing_rules=(
            "Fiecare cuvânt sau expresie în engleză apare în forma: cuvântul englez, pronunția aproximativă "
            "scrisă românesc în paranteze, apoi traducerea (ex: „apple (ăpăl) — măr”).",
            "Explicațiile, instrucțiunile și titlurile rămân în română; numai cuvintele predate sunt în engleză.",
            "Maximum 6-8 cuvinte noi într-un material, grupate pe o singură temă (culori, animale, familie, "
            "numere, mâncare).",
            "Nu explica reguli de gramatică engleză la clasele mici; dă expresii întregi, de folosit ca atare.",
        ),
        vocabulary=(
            "hello", "goodbye", "please", "thank you", "yes", "no", "cat", "dog", "red", "blue",
            "one", "two", "three", "mother", "father", "school", "book",
        ),
        avoid=("present perfect", "conditional", "phrasal verbs", "texte lungi în engleză"),
        visual_templates=("parts", "free", "process"),
        slide_arc=("intro", "vocabulary", "example", "practice", "recap"),
        example_hint="scene scurte de dialog: la școală, în magazin, la joacă",
        allows_foreign_language=True,
    ),
    SubjectProfile(
        id="religie",
        label="Religie",
        emoji="🕊️",
        motif="general",
        focus="Povestiri cu tâlc, sărbători și valori — cu respect pentru toți.",
        keywords=("religie", "religios", "sarbatoare", "crede"),
        grades=(0, 1, 2, 3, 4),
        writing_rules=(
            "Scrie despre valori (bunătate, iertare, recunoștință, ajutorul dat celor din jur) și despre "
            "obiceiuri de sărbătoare, prin povestiri scurte cu tâlc.",
            "Formulează cu respect pentru orice copil din clasă, inclusiv pentru cei de altă religie sau "
            "fără religie: „mulți oameni cred că...”, „la noi se obișnuiește...”.",
            "Nu afirma că o credință e singura corectă, nu compara religii, și nu descrie pedepse, "
            "păcat sau frică.",
            "Nu da sfaturi de practică religioasă (ce să facă, când, cum) — rămâi la povestire și la valoare.",
        ),
        vocabulary=(
            "bunătate", "iertare", "recunoștință", "ajutor", "milostenie", "sărbătoare", "colind",
            "post", "rugăciune", "biserică", "poveste cu tâlc", "pildă", "respect",
        ),
        avoid=("iad", "pedeapsă divină", "păcat de moarte", "comparație între religii", "convertire"),
        visual_templates=("parts", "process", "free"),
        slide_arc=("intro", "story", "concept", "practice", "recap"),
        example_hint="fapte bune mici, de zi cu zi, pe care un copil le poate face chiar azi",
    ),
    # The fallback for a free-typed subject the matcher doesn't recognize.
    # Deliberately last and deliberately generic: broad enough not to
    # mislead the model about a subject nobody declared.
    SubjectProfile(
        id="general",
        label="Altă materie",
        emoji="✨",
        motif="general",
        focus="Profil general — pentru o materie scrisă liber, care nu e în listă.",
        keywords=(),
        grades=(0, 1, 2, 3, 4),
        writing_rules=(
            "Pornește de la ceva familiar copilului și construiește o singură idee nouă pe rând.",
            "Folosește termenii corecți ai domeniului, dar explică-i pe loc, simplu.",
            "Nu afirma cifre, date sau nume de care nu ești sigur.",
        ),
        vocabulary=(),
        avoid=(),
        visual_templates=("process", "parts", "bar_chart", "free"),
        slide_arc=("intro", "concept", "example", "practice", "recap"),
        example_hint="exemple din viața de zi cu zi a unui copil din România",
    ),
]

_BY_ID: Dict[str, SubjectProfile] = {p.id: p for p in PROFILES}
GENERAL = _BY_ID["general"]


def _fold(text: str) -> str:
    """Lowercase, diacritic-stripped text — so "Matematică", "matematica"
    and "MATEMATICA" all match the same keywords. Kept local rather than
    imported from `pptx_theme`: that module folds *outline text* to guess a
    palette, this one folds a *subject name* the teacher chose, and the two
    have no reason to stay coupled."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def match(subject_text: str) -> SubjectProfile:
    """The profile for a free-typed or legacy subject *name* (what the UI
    used to send, and still sends as the human label). Exact id first, then
    label, then keyword prefix matching; `GENERAL` when nothing matches —
    never raises, since a teacher may type anything into the field."""
    folded = _fold(subject_text).strip()
    if not folded:
        return GENERAL
    if folded in _BY_ID:
        return _BY_ID[folded]
    for profile in PROFILES:
        if _fold(profile.label) == folded:
            return profile
    tokens = re.findall(r"[a-z0-9]+", folded)
    for profile in PROFILES:
        for keyword in profile.keywords:
            if " " in keyword:
                if keyword in folded:
                    return profile
            elif any(token.startswith(keyword) for token in tokens):
                return profile
    return GENERAL


def get(subject_id: Optional[str], subject_text: str = "") -> SubjectProfile:
    """The profile for a request: the explicit id the UI sent when it knows
    one, falling back to matching the typed name."""
    if subject_id and subject_id in _BY_ID:
        return _BY_ID[subject_id]
    return match(subject_text or subject_id or "")


def for_grade(grade: int) -> List[SubjectProfile]:
    return [p for p in PROFILES if grade in p.grades]


# --- the teacher's per-subject overrides --------------------------------


def _clean_list(value, allowed: Optional[Sequence[str]] = None, limit: int = 40) -> List[str]:
    """Normalizes a stored override list, dropping blanks/duplicates (and
    anything outside `allowed`). A hand-edited settings.json can't break a
    generation — at worst an override is ignored."""
    if isinstance(value, str):
        items = [part.strip() for part in re.split(r"[,\n;]", value)]
    elif isinstance(value, (list, tuple)):
        items = [str(part).strip() for part in value]
    else:
        return []
    seen: List[str] = []
    for item in items:
        if not item or item in seen:
            continue
        if allowed is not None and item not in allowed:
            continue
        seen.append(item)
        if len(seen) >= limit:
            break
    return seen


@dataclass(frozen=True)
class ResolvedSubject:
    """A profile plus the teacher's overrides for it — what every prompt
    builder and pipeline actually reads. Built by `resolve`, so no caller
    has to know whether a value came from code or from Settings."""

    profile: SubjectProfile
    label: str
    writing_rules: Tuple[str, ...]
    vocabulary: Tuple[str, ...]
    avoid: Tuple[str, ...]
    visual_templates: Tuple[str, ...]
    slide_arc: Tuple[str, ...]
    extra_prompt: str
    model: str  # "" = use the model the teacher picked for this generation
    style: Dict[str, str]  # tone/length/detail overrides; only keys that are set
    deck_overrides: Dict[str, object]
    enabled: bool

    @property
    def id(self) -> str:
        return self.profile.id

    def prompt_block(self) -> str:
        """The subject's own section of the system prompt. One block, built
        here so `prompts.with_subject_profile` has nothing to decide."""
        lines = [f"Materia: {self.label}."]
        for rule in self.writing_rules:
            lines.append(f"- {rule}")
        if self.vocabulary:
            lines.append(
                "- Folosește termenii proprii materiei, explicați pe loc, dintre aceștia (cât se potrivesc "
                f"subiectului): {', '.join(self.vocabulary)}."
            )
        if self.avoid:
            lines.append(
                "- Nu folosi și nu explica noțiuni peste nivelul clasei, în special: "
                f"{', '.join(self.avoid)}."
            )
        if self.profile.example_hint:
            lines.append(f"- Exemplele potrivite aici sunt: {self.profile.example_hint}.")
        if self.extra_prompt.strip():
            lines.append(f"- Cerință suplimentară a profesorului pentru această materie: {self.extra_prompt.strip()}")
        return "\n".join(lines)


def resolve(subject_id: Optional[str], subject_text: str = "") -> ResolvedSubject:
    """The effective subject configuration: code defaults with the stored
    per-subject overrides applied on top."""
    profile = get(subject_id, subject_text)
    stored = settings_store.get_subject_overrides(profile.id)

    extra_vocab = _clean_list(stored.get("vocabulary_extra", ""))
    extra_avoid = _clean_list(stored.get("avoid_extra", ""))
    rules_extra = _clean_list(stored.get("rules_extra", ""), limit=12)
    templates = _clean_list(stored.get("visual_templates", []), allowed=ALL_VISUAL_TEMPLATES)
    arc = _clean_list(stored.get("slide_arc", []), allowed=tuple(SLIDE_ROLE_LABELS), limit=12)

    style = {
        key: str(stored.get(key) or "").strip()
        for key in ("tone", "length", "detail")
        if str(stored.get(key) or "").strip()
    }

    deck_overrides: Dict[str, object] = {}
    for key in ("slides_min", "slides_max", "bullets_min", "bullets_max"):
        try:
            value = int(stored.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if value > 0:
            deck_overrides[key] = value
    theme = str(stored.get("theme") or "").strip()
    if theme:
        deck_overrides["theme"] = theme

    # A free-typed subject keeps the name the teacher typed: it reached
    # the GENERAL profile precisely because no profile claimed it, and
    # telling the model the subject is "Altă materie" throws away the one
    # thing it was told about the request.
    typed = (subject_text or "").strip()
    fallback_label = typed if (profile is GENERAL and typed) else profile.label

    return ResolvedSubject(
        profile=profile,
        label=str(stored.get("label") or "").strip() or fallback_label,
        writing_rules=profile.writing_rules + tuple(rules_extra),
        vocabulary=profile.vocabulary + tuple(extra_vocab),
        avoid=profile.avoid + tuple(extra_avoid),
        visual_templates=tuple(templates) if templates else profile.visual_templates,
        slide_arc=tuple(arc) if arc else profile.slide_arc,
        extra_prompt=str(stored.get("extra_prompt") or ""),
        model=str(stored.get("model") or "").strip(),
        style=style,
        deck_overrides=deck_overrides,
        enabled=stored.get("enabled", True) is not False,
    )


def effective_deck(resolved: ResolvedSubject, deck: Optional[dict] = None) -> dict:
    """The deck house style for one subject: the global settings, with this
    subject's own overrides applied, and — when the teacher left the theme
    on "Automat" — the subject's palette pinned explicitly.

    That last part is why this exists: `pptx_theme.pick_theme` guesses a
    palette from the title's keywords, which is a decent fallback but a
    poor second-best when the teacher has literally told us the subject."""
    base = dict(settings_store.get_deck_settings() if deck is None else deck)
    base.update(resolved.deck_overrides)
    if base.get("theme", "auto") == "auto" and resolved.profile.motif:
        base["theme"] = resolved.profile.motif
    # Re-coerce so a subject override can't push a count outside bounds or
    # leave a reversed min/max range behind.
    return settings_store.coerce_deck(base)


def manifest() -> dict:
    """What the UI needs to render the subject picker and the per-subject
    fine-tuning panel: every profile, the stored overrides, and the
    vocabularies of visual templates and slide roles to choose from."""
    return {
        "subjects": [p.manifest() for p in PROFILES],
        "overrides": {p.id: settings_store.get_subject_overrides(p.id) for p in PROFILES},
        "override_defaults": settings_store.SUBJECT_OVERRIDE_DEFAULTS,
        "visual_templates": [{"value": v, "label": VISUAL_LABELS[v]} for v in ALL_VISUAL_TEMPLATES],
        "slide_roles": [{"value": k, "label": v} for k, v in SLIDE_ROLE_LABELS.items()],
    }
