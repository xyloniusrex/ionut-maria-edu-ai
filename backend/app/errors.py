"""Structured error taxonomy for the harness.

Every user-facing failure raises (or is wrapped into) a `HarnessError`
carrying a stable, English `code` plus three short Romanian strings: `what`
happened, `why` it likely happened, and `how` to fix it. This replaces ad
hoc exception strings so the UI — and whoever's debugging — can tell "the
API key is wrong" apart from "the model stalled" apart from "the sandbox
rejected the code" at a glance, instead of pattern-matching free text.

To add a new code: see `.claude/skills/add-error-code/SKILL.md`.
"""

from dataclasses import dataclass
from typing import Optional


_REGISTRY: dict = {}


@dataclass(frozen=True)
class ErrorSpec:
    code: str
    what: str
    why: str
    how: str

    def __post_init__(self) -> None:
        _REGISTRY[self.code] = self


def get_spec(code: str) -> ErrorSpec:
    """Looks up a previously-defined ErrorSpec by its code — lets a caller
    that only has a bare code string (e.g. a PluginResult.code crossing a
    dataclass boundary) reconstruct the full what/why/how."""
    return _REGISTRY.get(code, E_UNKNOWN)


class HarnessError(ValueError):
    """Subclasses ValueError so it flows through existing `except ValueError`
    handling (pydantic validators, generate.py's finalize/save-edit error
    handling) unchanged, while carrying the richer code/what/why/how."""

    def __init__(self, spec: ErrorSpec, *, detail: Optional[str] = None):
        self.code = spec.code
        self.what = spec.what
        self.why = spec.why
        self.how = spec.how
        self.detail = detail
        super().__init__(f"[{spec.code}] {spec.what}")

    def to_dict(self) -> dict:
        d = {"code": self.code, "what": self.what, "why": self.why, "how": self.how}
        if self.detail:
            d["detail"] = self.detail
        return d


# --- the catalog: one ErrorSpec per failure mode the harness can produce ---

E_AUTH_MISSING = ErrorSpec(
    code="E_AUTH_MISSING",
    what="Nu există o cheie API NVIDIA configurată.",
    why="Nicio cheie nu a fost salvată din Setări, și nici în fișierul .env al serverului.",
    how='Deschide Setările și salvează o cheie API NVIDIA (gratuită, de pe build.nvidia.com).',
)

E_IDLE_TIMEOUT = ErrorSpec(
    code="E_IDLE_TIMEOUT",
    what="Modelul a amuțit în timpul generării și nu a mai trimis nimic, așa că generarea a fost oprită.",
    why=(
        "Cheia API este validă — timeoutul nu are nicio legătură cu ea. Nu e vorba nici de o "
        "generare lentă: cronometrul se resetează la fiecare semn de viață al modelului (inclusiv "
        "la „gândire”), iar așteptarea până la primul token are propria limită, mult mai mare. "
        "Deci modelul chiar s-a blocat, sau conexiunea a picat în mijlocul răspunsului."
    ),
    how=(
        "Încearcă din nou — de obicei merge a doua oară. Dacă se repetă cu același model, alege "
        "altul din listă: unele modele NVIDIA se blochează fără să dea eroare. Timeoutul se poate "
        "crește din Setări → Model și conexiune."
    ),
)

E_EMPTY_RESPONSE = ErrorSpec(
    code="E_EMPTY_RESPONSE",
    what="Modelul a răspuns gol.",
    why='Probabil a epuizat limita de tokeni cât încă "gândea", fără să ajungă la răspunsul propriu-zis.',
    how="Încearcă din nou, sau alege un alt model.",
)

E_UPSTREAM_ERROR = ErrorSpec(
    code="E_UPSTREAM_ERROR",
    what="Apelul către API-ul NVIDIA a eșuat.",
    why="Serverul NVIDIA a răspuns cu o eroare, sau modelul ales nu mai este disponibil pentru acest cont.",
    how="Verifică lista de modele live din Setări, sau încearcă din nou în câteva momente.",
)

E_UNKNOWN_SKILL = ErrorSpec(
    code="E_UNKNOWN_SKILL",
    what="Tip de conținut necunoscut.",
    why="Id-ul de tip de conținut trimis nu corespunde niciunui skill înregistrat.",
    how="Reîncarcă pagina ca să iei din nou lista curentă de tipuri de conținut.",
)

E_UNKNOWN_PLUGIN = ErrorSpec(
    code="E_UNKNOWN_PLUGIN",
    what="Plugin necunoscut.",
    why="Id-ul de plugin trimis nu corespunde niciunui plugin înregistrat.",
    how="Reîncarcă pagina ca să iei din nou lista curentă de plugin-uri.",
)

E_JSON_PARSE = ErrorSpec(
    code="E_JSON_PARSE",
    what="Răspunsul modelului nu a putut fi interpretat ca JSON valid.",
    why="Modelul a scris text în plus în jurul JSON-ului, sau structura nu respectă formatul cerut.",
    how="Încearcă din nou — de obicei un al doilea răspuns e corect — sau alege un alt model.",
)

E_MARKDOWN_PARSE = ErrorSpec(
    code="E_MARKDOWN_PARSE",
    what="Răspunsul modelului nu a putut fi interpretat ca o structură de prezentare validă.",
    why="Modelul nu a scris cel puțin un titlu (# ...) și un slide (## ...), așa cum cere formatul Markdown.",
    how="Încearcă din nou — de obicei un al doilea răspuns e corect — sau alege un alt model.",
)

E_ANIMATION_SPEC = ErrorSpec(
    code="E_ANIMATION_SPEC",
    what="Schema de animație generată nu este validă.",
    why="Modelul nu a completat corect câmpurile șablonului ales (sequence/counting/bar_growth).",
    how="Încearcă din nou, sau alege un alt model — unele modele respectă mai bine formatul cerut.",
)

E_SANDBOX_REJECTED = ErrorSpec(
    code="E_SANDBOX_REJECTED",
    what="Codul generat a fost respins înainte de a rula.",
    why="Codul conține un import sau o funcție interzisă în sandbox, sau are o eroare de sintaxă.",
    how="Încearcă din nou — codul e generat automat din șablon, nu de model, deci e rar; raportează dacă persistă.",
)

E_SANDBOX_TIMEOUT = ErrorSpec(
    code="E_SANDBOX_TIMEOUT",
    what="Codul generat a durat prea mult și a fost întrerupt.",
    why="Animația cerea prea multe cadre sau calcule pentru limita de timp a sandboxului.",
    how="Încearcă un subiect mai simplu (mai puține elemente de numărat/etape).",
)

E_SANDBOX_FAILED = ErrorSpec(
    code="E_SANDBOX_FAILED",
    what="Rularea codului în sandbox a eșuat.",
    why="Scriptul generat a întâlnit o eroare la execuție, sau nu a produs fișierul GIF așteptat.",
    how="Încearcă din nou; dacă problema persistă cu orice subiect, verifică terminalul de debug.",
)

E_SAVE_FAILED = ErrorSpec(
    code="E_SAVE_FAILED",
    what="Materialul generat nu a putut fi salvat pe disc.",
    why="Subfolderul configurat în Setări nu este valid, sau a apărut o eroare la scriere pe disc.",
    how="Verifică locul de salvare din Setări (trebuie să fie în interiorul Desktop-ului).",
)

E_PLUGIN_NOT_CONFIGURED = ErrorSpec(
    code="E_PLUGIN_NOT_CONFIGURED",
    what="Plugin-ul nu este configurat.",
    why="Lipsesc unul sau mai multe câmpuri obligatorii din Setări pentru acest plugin.",
    how="Completează câmpurile cerute din Setări pentru acest plugin.",
)

E_PLUGIN_UPSTREAM_ERROR = ErrorSpec(
    code="E_PLUGIN_UPSTREAM_ERROR",
    what="Plugin-ul a eșuat la trimitere.",
    why="Serviciul extern (ex: GitHub) a respins cererea — token invalid, repo inexistent, sau altă eroare a lui.",
    how="Verifică datele plugin-ului din Setări (token, repo, branch) și încearcă din nou.",
)

E_STREAM_TRUNCATED = ErrorSpec(
    code="E_STREAM_TRUNCATED",
    what="Legătura cu serverul s-a întrerupt în timpul generării, înainte de a primi rezultatul.",
    why=(
        "Serverul backend a repornit în timpul generării (se repornește singur la orice modificare "
        "a codului din backend/app), containerul a fost oprit, sau rețeaua locală a picat."
    ),
    how=(
        "Apasă din nou „Generează”. Dacă se repetă des, verifică fereastra în care rulează "
        "„docker compose up” — o repornire a backend-ului apare acolo ca „Reloading...”."
    ),
)

E_POST_PROCESS_TIMEOUT = ErrorSpec(
    code="E_POST_PROCESS_TIMEOUT",
    what="Agenții au încetat să mai raporteze orice activitate, așa că pasul de după generare a fost oprit.",
    why=(
        "Nu e vorba de o generare lentă: cronometrul se resetează la fiecare pas raportat de un "
        "agent, deci o prezentare cu treizeci de pași rulează cât îi trebuie. A fost liniște "
        "completă — cel mai probabil un subagent (de ilustrații sau de desen) a rămas blocat "
        "așteptând un răspuns de la NVIDIA care nu a mai venit."
    ),
    how=(
        "Încearcă din nou. Dacă se repetă, oprește „Diagrame generate automat” / „Desene libere” "
        "din Setări — materialul se va genera fără ilustrații, dar fără pasul care se blochează."
    ),
)

E_MEMORY_NOT_FOUND = ErrorSpec(
    code="E_MEMORY_NOT_FOUND",
    what="Memoria salvată nu mai există.",
    why="A fost ștearsă între momentul în care pagina a citit lista și momentul salvării.",
    how="Reîncarcă lista de memorii din Setări → Memorii salvate.",
)

E_MEMORY_EMPTY = ErrorSpec(
    code="E_MEMORY_EMPTY",
    what="O memorie are nevoie de un text.",
    why="Câmpul textului a fost trimis gol.",
    how="Scrie într-o propoziție ce trebuie ținut minte (ex: „Clasa are 24 de elevi”).",
)

E_SHELL_MISSING = ErrorSpec(
    code="E_SHELL_MISSING",
    what="Shell-ul cerut pentru terminal nu există în container.",
    why=(
        "Setările cer explicit fish, dar imaginea backend nu îl are instalat — se întâmplă "
        "dacă imaginea a fost construită înainte ca fish să fie adăugat în Dockerfile."
    ),
    how=(
        "Rulează „docker compose build backend” apoi „docker compose up -d”, sau pune shell-ul "
        "pe „auto” în Setări → Terminal (atunci se folosește bash)."
    ),
)

E_REFINE_OFF = ErrorSpec(
    code="E_REFINE_OFF",
    what="Modificările cerute în clar („mai simplu”, „adaugă un exemplu”) sunt oprite.",
    why=(
        "Agentul de modificări este dezactivat în Setări → Agenți, așa că materialul poate fi "
        "schimbat doar de mână, din editor."
    ),
    how="Pornește „Agent de modificări (întrebarea de după)” în Setări → Agenți.",
)

E_REFINE_PARSE = ErrorSpec(
    code="E_REFINE_PARSE",
    what="Modelul a răspuns la cererea de modificare, dar răspunsul nu a putut fi citit.",
    why=(
        "Modelul a trimis altceva decât materialul întreg — de obicei doar partea schimbată, "
        "sau o explicație în loc de conținut."
    ),
    how=(
        "Încearcă din nou, formulând mai concret ce să schimbe (ex: „la slide 3, înlocuiește "
        "exemplul”). Materialul de pe ecran nu a fost modificat."
    ),
)

E_REFINE_UNSUPPORTED = ErrorSpec(
    code="E_REFINE_UNSUPPORTED",
    what="Acest tip de material nu poate fi modificat prin cereri în clar.",
    why="Nu există încă o rețetă de modificare pentru acest tip de conținut.",
    how="Modifică materialul direct din editor și salvează.",
)

E_INTERNAL = ErrorSpec(
    code="E_INTERNAL",
    what="Generarea s-a oprit din cauza unei erori în aplicație, nu la NVIDIA.",
    why=(
        "Un bug în codul aplicației. Până acum astfel de erori erau raportate ca „apelul către "
        "NVIDIA a eșuat”, ceea ce trimitea căutarea exact în direcția greșită."
    ),
    how=(
        "Tipul exact al erorii e în „Detaliu” mai jos, iar urma completă (traceback) e în "
        "fereastra cu „docker compose up”. Dacă ai actualizat aplicația recent, cel mai probabil "
        "de acolo vine."
    ),
)

E_UNKNOWN = ErrorSpec(
    code="E_UNKNOWN",
    what="A apărut o eroare neprevăzută.",
    why="Eroare necunoscută, necatalogată încă în acest sistem.",
    how="Încearcă din nou; dacă problema persistă, verifică terminalul de debug pentru detalii.",
)
