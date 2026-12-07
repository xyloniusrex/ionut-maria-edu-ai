# Asistent Educațional AI 🌈

Aplicație web pentru profesori/părinți care generează, cu ajutorul modelelor
AI de pe [NVIDIA API Catalog](https://build.nvidia.com), materiale educaționale
în limba română pentru elevii din clasele 0-IV:

- **Lecții** — explicații scurte, pe înțelesul copiilor
- **Povești** — povești educative cu personaje simpatice
- **Quiz-uri** — întrebări cu variante de răspuns, cu explicații
- **Prezentări PowerPoint** — fișier `.pptx` generat automat, cu design colorat
- **Animații** — animații scurte generate ca cod Python (matplotlib), rulate
  într-un sandbox izolat și exportate ca `.gif`

Fiecare material e construit de o **echipă de agenți**: unul planifică, iar
apoi fiecare slide / secțiune / întrebare primește agentul lui, care scrie,
verifică, adaugă notița profesorului și desenează diagrama — vezi
[Agenți și subagenți](#agenți-și-subagenți). Totul e **reglat pe materie**
(cum se scrie la matematică, ce se desenează la geografie, ce termeni se
folosesc la științe — vezi [Materii](#materii-reglaj-fin-pe-fiecare-materie)),
iar lucrurile despre clasa ta pe care modelul trebuie să le țină minte se
salvează ca [memorii](#memorii-salvate).

Interfața permite alegerea modelului NVIDIA folosit (vezi `backend/app/services/catalog.py`),
are o pagină de **Setări** împărțită în zece secțiuni (model și conexiune,
pedagogie, materii, agenți, prezentări, lecții/povești/quiz, desene, memorii,
terminal, salvare și integrări) cu un câmp de căutare, și include un
**terminal de debug** (shell real, în browser, cu autocompletare în stil fish)
conectat direct la containerul backend. Tema e întunecată (dark).

Generarea se vede în timp real (streaming, cu buton de **⏹ Oprește**), orice
material generat poate fi editat direct în pagină și re-salvat, se salvează
automat pe `~/Desktop` al calculatorului tău, iar quiz-urile au un buton care
lansează o pagină interactivă separată pentru elevi.

## Arhitectură

```
┌────────────────────┐        ┌───────────────────────┐        ┌─────────────────────┐
│   frontend (Vite)  │  HTTP  │   backend (FastAPI)    │  HTTPS │  NVIDIA API Catalog  │
│   React + xterm.js │ ─────▶ │  model picker,          │ ─────▶ │  (integrate.api.    │
│   :5173            │  WS    │  generate/*, /ws/term.  │        │   nvidia.com)        │
└────────────────────┘        └───────────────────────┘        └─────────────────────┘
```

Două containere, orchestrate cu `docker-compose.yml`:

- `backend` — FastAPI, apelează NVIDIA prin SDK-ul `openai` (endpoint compatibil
  OpenAI), construiește fișiere `.pptx` cu `python-pptx`, și expune un shell
  de debug prin WebSocket (`/ws/terminal`, folosind `ptyprocess`). Un singur
  răspuns către browser (NDJSON) duce și textul generat, și fiecare pas al
  fiecărui agent, în timp real.
- `frontend` — React + Vite + TypeScript, cu `@xterm/xterm` pentru terminalul
  din browser.

## Instalare pe Windows (pas cu pas)

Instrucțiunile de mai jos sunt gândite pentru Windows 10/11 și se pot copia
și lipi direct. Nu e nevoie să știi programare — doar să copiezi comenzile.

### Pasul 1 — Instalează Docker Desktop

1. Descarcă Docker Desktop de aici: <https://www.docker.com/products/docker-desktop/>
2. Instalează-l (lasă bifată opțiunea „Use WSL 2”), apoi **repornește
   calculatorul**.
3. Pornește „Docker Desktop” din meniul Start și așteaptă până scrie
   **„Engine running”** (balena din bara de jos devine stabilă).

Dacă instalarea cere WSL, deschide **PowerShell ca Administrator**
(click dreapta pe Start → „Terminal (Admin)”) și rulează:

```powershell
wsl --install
```

Apoi repornește calculatorul.

### Pasul 2 — Instalează Git

Descarcă și instalează Git de aici: <https://git-scm.com/download/win>
(toate opțiunile implicite sunt bune).

Verifică, în PowerShell:

```powershell
git --version
docker --version
docker compose version
```

Dacă toate trei afișează o versiune, poți continua.

### Pasul 3 — Descarcă aplicația

Deschide **PowerShell** (nu e nevoie de Administrator) și copiază:

```powershell
cd $HOME
git clone https://github.com/xyloniusrex/ionut-maria-edu-ai.git
cd ionut-maria-edu-ai
```

### Pasul 4 — Ia o cheie API gratuită de la NVIDIA

1. Intră pe <https://build.nvidia.com> și fă-ți cont (gratuit).
2. Deschide orice model din listă și apasă **„Get API Key”**.
3. Copiază cheia (începe cu `nvapi-...`) și păstrează-o — o vei lipi în
   aplicație la Pasul 6.

### Pasul 5 — Pornește aplicația

În același PowerShell, din folderul `ionut-maria-edu-ai`:

```powershell
docker compose up --build
```

Prima pornire durează câteva minute (se descarcă și se construiesc
containerele). Lasă fereastra PowerShell **deschisă** cât timp folosești
aplicația — acolo rulează serverul.

### Pasul 6 — Deschide aplicația în browser

```powershell
start http://localhost:5173
```

În pagină, apasă **„⚙️ Setări”**, lipește cheia API NVIDIA și apasă
„Salvează”. Gata — poți genera materiale.

### Comenzi utile (copy-paste)

| Ce vrei să faci | Comandă (PowerShell, din folderul aplicației) |
| --- | --- |
| Pornire normală (după prima instalare) | `docker compose up` |
| Pornire în fundal | `docker compose up -d` |
| Oprire | `docker compose down` |
| Repornire după o actualizare | `docker compose up --build` |
| Actualizare la ultima versiune | `git pull` apoi `docker compose up --build` |
| Vezi logurile | `docker compose logs -f` |
| Reconstruiește de la zero (dacă e stricat) | `docker compose down -v` apoi `docker compose build --no-cache` apoi `docker compose up` |
| Revii în folderul aplicației | `cd $HOME\ionut-maria-edu-ai` |

### Unde se salvează fișierele

Materialele generate (`.pptx`, `.gif`, text) ajung automat pe **Desktop**-ul
tău (`C:\Users\<numele-tău>\Desktop`). Folderul Desktop e montat în
container, deci aplicația poate scrie doar acolo, nicăieri altundeva.

### Probleme frecvente

- **„docker: command not found” / „nu e recunoscut”** — Docker Desktop nu e
  pornit sau nu e instalat. Pornește-l din meniul Start și așteaptă
  „Engine running”.
- **„port is already allocated”** — alt program folosește portul 5173 sau
  8000. Oprește-l, sau rulează `docker compose down` și încearcă din nou.
- **Pagina nu se deschide** — verifică fereastra PowerShell: dacă vezi erori,
  rulează `docker compose down` apoi `docker compose up --build`.
- **Generarea durează un minut sau două** — așa e gândită, cu agenții porniți:
  după ce planul e scris, fiecare slide/secțiune/întrebare e scrisă, verificată
  și ilustrată de agentul ei, deci o prezentare face `1 + slide-uri × 3-4`
  apeluri. Lângă mesaj apare un contor de secunde, iar lista de agenți arată
  exact la ce se lucrează. Dacă vrei rapid în loc de bogat: oprește agenții
  (Setări → Agenți), sau doar „Diagrame generate automat” / „Desene libere”.
  Bugetul total (implicit 8 minute, `E_POST_PROCESS_TIMEOUT` după) se schimbă
  din Setări → Agenți.
- **„Legătura cu serverul s-a întrerupt” (`E_STREAM_TRUNCATED`)** — backend-ul
  a repornit în timpul generării. Se repornește singur la **orice** modificare
  a unui fișier din `backend/app`, deci apare mai ales dacă editezi codul în
  timp ce aplicația generează. Apasă din nou „Generează”.
- **„Modelul a răspuns gol” (`E_EMPTY_RESPONSE`)** — unele modele „gândesc”
  atât de mult încât își consumă tot bugetul de tokeni fără să scrie nimic.
  Pentru planul materialului aplicația reîncearcă automat o dată; dacă și a
  doua oară iese gol, alege alt model (pentru prezentări, **Nemotron 3 Ultra**
  e cel măsurat ca fiind cel mai constant — vezi comentariul din
  `backend/app/services/catalog.py`). Pentru subagenți, același lucru e
  rezolvat automat de [modelul de rezervă](#modelul-de-rezervă): pașii marcați
  cu ↺ în lista de agenți sunt cei făcuți așa.
- **Un slide are idei mai scurte decât celelalte** — agentul lui de text a
  eșuat și s-au folosit ideile din planul arhitectului (rezumatul „Ce au făcut
  agenții” arată `fallback` pentru acel slide). Regenerează, sau editează
  slide-ul direct în pagină.
- **„invalid API key” / 401** — cheia NVIDIA e greșită sau expirată. Ia una
  nouă de pe <https://build.nvidia.com> și salvează-o din „⚙️ Setări”.
- **Nu apar fișiere pe Desktop** — în Docker Desktop → Settings → Resources →
  File sharing, asigură-te că discul `C:` e partajat, apoi repornește
  containerele.

## Instalare pe Linux / macOS

```bash
git clone https://github.com/xyloniusrex/ionut-maria-edu-ai.git
cd ionut-maria-edu-ai
docker compose up --build
```

Apoi deschide `http://localhost:5173` și salvează cheia API din „⚙️ Setări”.

Alternativ, poți pune cheia în `.env` (`cp .env.example .env`, completează
`NVIDIA_API_KEY`) — dacă nu există nimic salvat prin interfață, backend-ul
foloseşte valoarea din `.env`. Cheia salvată din interfață are prioritate și
e persistată în `backend/data/settings.json` (fișier local, ignorat de git,
montat ca volum în container).

Backend-ul rulează pe `:8000` (cu `--reload`, așa că editările din
`backend/app` se reflectă live), frontend-ul pe `:5173` (hot reload Vite).

## Modele disponibile

Lista curată din `backend/app/services/catalog.py` conține modele verificate
direct contra `GET /v1/models` al NVIDIA (Nemotron 3.5 Lightning/Bolt,
Nemotron 3 Ultra, Mistral Large 4, Gemma 3 12B, Kimi K3.1 Pro, GLM 5.3 Flash,
MiniMax M3.1 Flash). `GET /api/models` afișează și lista live efectiv
disponibilă (`live_available`), ca să poți verifica rapid dacă un model a
fost retras. Dacă vrei alt model (inclusiv unul care nu e încă în lista
curată — de exemplu un DeepSeek, dacă NVIDIA îl va găzdui vreodată), poți
introduce direct ID-ul lui în câmpul „Sau introdu alt ID de model NVIDIA” din
interfață, fără să editezi codul.

⚠️ NVIDIA retrage și înlocuiește frecvent modelele găzduite — dacă un model
începe să dea `410 Gone`, verifică lista live și înlocuiește-l în catalog.

## Agenți și subagenți

Un material nu mai e rezultatul unui singur apel către model. Un apel care
scrie șapte slide-uri dintr-o suflare își împarte atenția între ele: slide-ul
cinci iese cu idei de trei cuvinte, calculul de pe slide-ul doi nu e recitit
de nimeni, iar decizia „ce diagramă pun pe fiecare slide” se ia o singură
dată, înainte ca textul final să existe.

Așa că generarea are două etape:

1. **Arhitectul** — singurul apel pe care îl vezi scris live. Nu scrie
   materialul, scrie *planul*: ce slide-uri/secțiuni/întrebări există, ce rol
   pedagogic are fiecare (introducere, noțiune, exemplu, exercițiu,
   recapitulare — succesiunea e cea a materiei) și ce trebuie să acopere.
2. **Un agent per unitate**, toți în paralel. Fiecare slide (sau secțiune de
   lecție, sau întrebare de quiz) are agentul lui, care își cheamă proprii
   **subagenți**:

| Subagent | Ce face |
| --- | --- |
| text | Scrie ideile acelui slide, la numărul cerut în Setări, cu termenul cheie îngroșat |
| verificare | Recitește ce s-a scris și corectează: un calcul greșit, un termen peste nivelul clasei, o propoziție trunchiată, prea multe sau prea puține idei |
| notiță | Scrie linia „> ...” — ce poate spune profesorul cu voce tare |
| diagramă | Decide, din textul final al acelui slide, dacă o diagramă ajută — și o completează, doar din șabloanele permise materiei |

Textul și verificarea merg în ordine (nu ai ce verifica înainte să existe
textul); notița și diagrama rulează simultan după ele, pentru că amândouă
depind doar de textul final. Slide-urile merg în paralel între ele, limitate
de un singur „semafor” (Setări → Agenți → *Apeluri în paralel*), pentru că
NVIDIA limitează numărul de cereri pe minut, nu pentru că ar fi o problemă de
performanță.

Același tipar, pentru celelalte materiale:

- **lecție / poveste** (`services/text_pipeline.py`) — planificator de
  secțiuni, un agent care scrie fiecare secțiune, o verificare finală care
  netezește trecerile. Povestea e asamblată fără titluri de secțiune (cititorul
  nu trebuie să vadă cusăturile), lecția le păstrează.
- **quiz** (`services/quiz_pipeline.py`) — planificatorul decide ce verifică
  fiecare întrebare (ca să nu se suprapună), un agent scrie fiecare întrebare,
  iar un subagent verifică, întrebare cu întrebare, că răspunsul marcat drept
  corect *este* corect. E singura verificare care contează cu adevărat aici: un
  copil care răspunde bine și e notat greșit învață exact pe dos.
- **animație** — n-are pipeline, intenționat: apelul ei produce deja doar un
  plan (un șablon completat), iar codul animației e generat determinist.

### Ce se vede și ce se întâmplă când un agent eșuează

Fiecare pas al fiecărui subagent ajunge în interfață în timp real, grupat pe
unități (`Slide 3 · ...` cu câte un indicator per subagent), iar după generare
rămâne un rezumat „Ce au făcut agenții”, cu corecturile făcute de subagentul de
verificare. O generare de un minut și jumătate arată ce face în fiecare
secundă, în loc să arate o rotiță.

Nimic nu e fatal, la niciun nivel:

| Ce eșuează | Ce se întâmplă |
| --- | --- |
| Un subagent de text | Slide-ul folosește ideile din planul arhitectului |
| Subagentul de verificare | Textul rămâne așa cum a fost scris |
| Subagentul de diagramă sau desenul | Slide-ul rămâne doar cu text |
| Planul (nu se poate citi) | `E_MARKDOWN_PARSE` — singura eroare adevărată (la lecție/poveste nici asta: se folosește textul generat) |

### Modelul de rezervă

Unele modele NVIDIA „gândesc” până își consumă tot bugetul de tokeni și
răspund **gol** — la fel, de fiecare dată, cu același prompt (vezi comentariul
din `services/catalog.py`). Măsurat pe o lecție cu cinci secțiuni, cu modelul
implicit din catalog: două secțiuni au consumat câte două încercări întregi
(60-80s) fără să scrie nimic. A reîncerca cu *același* model nu poate repara
asta.

Deci: după reîncercările configurate, ultima încercare a unui subagent se face
pe Nemotron 3 Ultra (măsurat ca fiind de încredere pentru apeluri scurte și
structurate), iar un pas care a eșuat de două ori la rând pornește direct cu el
pentru următoarele 3 minute. Pașii făcuți așa sunt marcați cu ↺ în interfață —
modelul ales de tine rămâne cel care scrie tot ce poate scrie, dar nu mai e
singura opțiune. Se poate opri din Setări → Agenți.

### Ce poți regla

Totul, din **Setări → Agenți**: pornit/oprit cu totul (atunci fiecare material
se face din exact un apel, ca înainte — de câteva ori mai rapid și mai ieftin,
dar vizibil mai sărac), câte apeluri în paralel, câte reîncercări, modelul de
rezervă, timeout-ul per subagent, bugetul total de după plan, și care tipuri de
material rămân pe calea cu un singur apel. Separat, **fiecare** dintre cei
paisprezece agenți are propriul model, propria temperatură și propriul buget de
tokeni, și poate fi oprit individual (cei fără de care nu există material sunt
marcați „obligatoriu”).

Cu agenții porniți, o prezentare costă aproximativ `1 + slide-uri × 3-4` apeluri
și durează un minut sau două, în loc de ~20 de secunde. E compromisul principal
al acestei arhitecturi și de aceea e un singur comutator.

## Materii (reglaj fin pe fiecare materie)

Materia era, până acum, un text pus în prompt: `(materia "Matematică")`. E cel
mai informativ lucru despre o cerere și merită mai mult — un slide de
matematică, unul de limba română și unul de geografie vor propoziții diferite,
vocabular diferit, exemple diferite, diagrame diferite și o identitate vizuală
diferită.

`backend/app/services/subjects.py` definește câte un profil pentru
douăsprezece materii din ciclul primar (plus un profil general pentru o
materie scrisă liber):

| Ce ține profilul | Exemplu |
| --- | --- |
| Reguli de scriere | La matematică: „fiecare idee conține cel puțin un număr sau un calcul scris explicit”, „verifică de două ori fiecare rezultat”. La istorie: „războaiele se menționează doar cât e strict necesar, fără cifre de victime”. |
| Termeni încurajați | La științe: rădăcină, tulpină, evaporare, condensare, grade Celsius |
| Noțiuni evitate | La matematică: ecuație, necunoscuta x, procente, radical |
| Diagrame permise | La matematică: calcul, grafic, părți. La geografie: harta României. La muzică: niciuna dintre cele numerice |
| Succesiunea slide-urilor | La științe: introducere → noțiune → etape → exemplu → recapitulare |
| Paleta vizuală | Motivul din `pptx_theme` — ales după materie, nu ghicit din cuvintele titlului |
| Clasele în care există | Istoria și geografia nu mai apar în selector la clasa pregătitoare |

Limba engleză e singura materie care relaxează o regulă a promptului de bază
(„scrii exclusiv în limba română” devine „explicațiile în română, cuvintele
predate în engleză, mereu cu traducere”) — nicio altă materie nu poate atinge
promptul de bază, nici din cod, nici din Setări.

Din **Setări → Materii** fiecare materie se reglează separat, fără să schimbi
nimic la celelalte: alt nume afișat, un model fixat doar pentru ea, altă temă
de culoare, alt ton/lungime/detaliu implicit, alt număr de slide-uri și de idei
pe slide, ce diagrame are voie, ce succesiune de roluri, reguli de scriere în
plus, termeni de folosit și de evitat, și o cerință suplimentară în text liber.
Tot ce lași gol (sau pe zero) se moștenește din setările generale. Panoul arată
și regulile pe care codul le trimite deja, ca să nu adaugi pe orb.

## Memorii salvate

Promptul personalizat de stil e un singur text, editat ca un tot, aplicat la
tot. Merge pentru un ton („scrie cu emoji”) și nu merge pentru lucrurile de
care un profesor are nevoie de fapt, care sunt multe, mici, și fiecare
adevărat doar uneori:

- „Clasa a III-a B are 24 de elevi, dintre care 3 cu CES.”
- „La matematică folosim metoda cu bețișoare, nu cu degetele.”
- „Nu folosi exemple cu animale de companie — un copil a pierdut câinele.”
- „La engleză, copiii știu deja culorile și numerele până la 10.”

Așa că o memorie e o înregistrare în sine: o propoziție, cu domeniul ei (toate
materiile sau una anume, toate clasele sau unele, toate tipurile de material
sau unele) și cu un comutator. Memoriile care se potrivesc generării curente
sunt adunate într-un bloc și adăugate **la final** în promptul de sistem — cel
mai specific lucru știut despre *această* clasă, deci are ultimul cuvânt față
de preferințele generale, dar tot nu poate atinge regulile de siguranță.

Se gestionează din **Setări → Memorii salvate** și, pentru că „modelul ar
trebui să știe asta” e un gând care îți vine în timp ce depanezi, și din
panoul de lângă terminalul de debug (același component, `MemoriesPanel`).
Numărul maxim trimis într-un prompt e reglabil (implicit 12, cele mai recente
întâi): peste ~12 fapte scurte, un model începe să ignore unele în liniște —
mai bine spus pe față decât trimise 50 și pretins că au ajuns toate.

## Terminalul de debug

Butonul „🖥️ Terminal debug” din interfață deschide un shell real **în
interiorul containerului backend**, util pentru:

- a verifica loguri / variabile de mediu,
- a testa manual cereri către NVIDIA API (`curl`, `python`),
- a inspecta fișierele generate.

### Autocompletare în stil fish

Shell-ul implicit e **fish**, pentru sugestiile lui automate: scrii începutul
unei comenzi folosite înainte și restul apare în gri — `→` (sau `Ctrl-F`) o
acceptă, `Tab` arată toate variantele.

Alegerea e server-side, nu un editor de linie scris în browser: fish își
desenează sugestiile direct în pty, așa că ajung în `xterm.js` ca text obișnuit
de terminal și continuă să funcționeze în orice program pornit *în* terminal
(`python`, `less`, un editor). Un autocomplete făcut în JavaScript s-ar fi
certat cu fiecare dintre ele.

Mai rămânea o problemă: sugestiile lui fish vin din istoric, iar pe un container
nou istoricul e gol. Așa că `services/shell_profile.py` scrie, o singură dată,
un istoric pre-completat cu comenzile cu care se depanează chiar această
aplicație (verificarea sănătății, lista de modele, setările salvate, ce s-a
salvat pe Desktop, agenții înregistrați) și un `config.fish` cu aceleași
comenzi ca scurtături (`health`, `models`, `conf`, `desktop`, `roles`, `mem`,
plus `edu-help` care le listează). De la prima tastă, `cu` sugerează deja
`curl -s localhost:8000/api/models | ...`. Ambele fișiere se scriu doar dacă nu
există, deci dacă le editezi rămân ale tale.

fish se instalează la construirea imaginii. Dacă ai o imagine mai veche,
terminalul cade pe bash și o spune; `docker compose build backend` apoi
`docker compose up -d` îl adaugă. Shell-ul, mărimea textului, pre-completarea
istoricului și panoul de memorii se schimbă din **Setări → Terminal**.

⚠️ Este un shell neîngrădit (nu e sandbox) — gândit strict pentru dezvoltare
locală. Nu expune portul `8000` către internet fără autentificare în fața lui.

## Prompt personalizat (stil)

Din „⚙️ Setări → Pedagogie și stil” poți salva un prompt de stil (ex: „scrie cu
multe emoji și fraze foarte scurte”, „folosește rime”). Acesta e adăugat la
fiecare cerere **peste** prompt-ul de bază din `prompts.py` — nu îl
înlocuiește, ca regulile de siguranță/limbaj/vârstă să se aplice mereu,
indiferent de stil.

Promptul de sistem al oricărei generări e construit într-un singur loc
(`routers/generate.py:_system_prompt`), în această ordine, fiecare strat
doar *adăugând* la cel de dinainte:

| Strat | De unde vine |
| --- | --- |
| Reguli de bază (limbă, vârstă, siguranță) | `prompts.base_system_prompt` — cod, inaccesibil din Setări |
| Regulile materiei | profilul materiei + ajustările ei (Setări → Materii) |
| Ton / lungime / detaliu | cele trei selectoare din bara din stânga |
| Prompt personalizat | Setări → Pedagogie și stil |
| Memorii salvate | Setări → Memorii salvate |

Același prompt întreg e dat *fiecărui* subagent, verbatim — deci nu există
niciun apel în aplicație care scrie fără regulile de siguranță, oricât de
adânc în pipeline e făcut.

## Stilul prezentărilor (toate .pptx-urile la fel)

Din „⚙️ Setări → Prezentări” se setează o singură dată cum arată și cum e
structurată *fiecare* prezentare generată după aceea (iar o materie poate
suprascrie tema și numărul de slide-uri/idei doar pentru ea — Setări →
Materii):

| Setare | Ce face |
| --- | --- |
| Temă de culoare | `Automat` = paleta se alege după materie (`pptx_theme.pick_theme`); o materie aleasă explicit fixează aceeași paletă pentru toate prezentările |
| Culoare principală / accent | Suprascriu culorile temei (ex. culorile școlii); gol = culorile temei |
| Font, Mărime text | Fontul și mărimea textului din slide-uri |
| Număr de slide-uri, Idei pe slide | Intervalele cerute modelului în prompt |
| Notițe pentru profesor | Linia `> ...` per slide — dacă e oprită, modelul nici nu o mai scrie |
| Diagrame generate automat | Pornește/oprește subagentul de diagrame (`diagram_subagent`) |
| Slide final, Numerotarea slide-urilor | Slide-ul „Mulțumim!” și numărul din colț |

Valorile implicite sunt în `backend/app/services/settings_store.py`
(`DECK_DEFAULTS`) — butonul **„Valori implicite”** le readuce. Sunt citite la
fiecare generare în două locuri: promptul arhitectului și al fiecărui agent de
slide (câte slide-uri/idei cere modelului) și generatorul de fișier
(`app/services/pptx_builder.py` + `pptx_theme.resolve_theme` — cum e desenat),
deci se aplică identic la fișierul `.pptx`, la previzualizarea din editor și la
diagrame. Ca să adaugi o setare nouă: un câmp în `DECK_DEFAULTS`, un rând în
`components/settings/DeckSection.tsx`, și citirea lui acolo unde contează.

### Același lucru, pentru celelalte materiale

Lungimea și structura lecțiilor/poveștilor erau scrise de mână în prompturile
lor („150-250 de cuvinte”, o secțiune de recapitulare, o întrebare de
reflecție), iar un quiz avea mereu exact cinci întrebări cu trei variante. Sunt
exact lucrurile pe care un profesor le vrea altfel pentru o recapitulare de
cinci minute și pentru o lecție întreagă, așa că acum sunt setări
(**Setări → Lecții, povești, quiz**): numărul de secțiuni (care e și numărul de
agenți care scriu în paralel), lungimea totală, recapitularea, întrebarea de
reflecție, ilustrația — iar pentru quiz-uri numărul de întrebări, de variante,
dificultatea și explicațiile.

### Mărimea textului pe slide (de ce nu mai „iese din slide”)

„Mărime text” e mărimea **maximă**. Dacă textul unui slide nu încape în caseta
lui, e micșorat automat, pas cu pas, până la 11pt — iar editorul arată exact
mărimea la care va fi scris în fișier și spune de ce („Textul va fi micșorat
automat la 16pt... ca să încapă lângă diagramă”).

Calculul e în `backend/app/services/text_fit.py` și e oglindit, caracter cu
caracter, în `frontend/src/slideFit.ts` — de aceea previzualizarea și fișierul
dau același număr. Până acum, `pptx_builder` lăsa PowerPoint să facă
micșorarea (`<a:normAutofit/>`), dar PowerPoint o recalculează doar când
cineva *editează* textul, nu când deschide fișierul: un slide cu prea mult
text se deschidea cu textul la mărime întreagă, ieșit în afara slide-ului.
(În LibreOffice arăta bine, pentru că acela recalculează imediat — motiv
pentru care bug-ul nu se vedea la o verificare rapidă.)

Geometria slide-ului (unde stă fiecare element, în inch) e într-un singur loc,
`pptx_builder.LAYOUT`, și e trimisă editorului odată cu prezentarea. Pânza din
editor e desenată din acele numere, în unități `cqw` (sutimi din lățimea
pânzei), deci e proporțională cu slide-ul real indiferent de mărimea ferestrei.

## Siguranța conținutului

- Toate prompturile (`backend/app/services/prompts.py`) instruiesc modelul să
  scrie exclusiv în română, cu vocabular simplu, ton cald, fără conținut
  violent sau înfricoșător, și exemple din viața de zi cu zi a copiilor.
- Animațiile sunt cod Python generat de model, executat în
  `backend/app/services/python_sandbox.py`: un utilizator Linux fără
  privilegii, limite dure de CPU/memorie/procese/mărime fișier (`prlimit`),
  o listă neagră la nivel de AST pentru importuri/funcții periculoase
  (`os`, `subprocess`, `socket`, `requests`, `eval`, `open`, ...), și un
  folder temporar șters după fiecare rulare, indiferent de rezultat. **Nu e**
  izolare la nivel de VM (gVisor/Firecracker) — accesul la rețea nu e blocat
  la nivel de kernel, doar căile standard către el sunt interzise la nivel de
  cod. Suficient pentru uz local, personal; nu expune acest backend pe
  internet.
- Fișierele generate se salvează pe `~/Desktop` real (montat ca
  `/host-desktop` în container) — vezi `backend/app/services/storage.py`
  pentru limitele de cale (nu se poate scrie în afara acelui folder).
- Tot conținutul e generat de AI — recomandăm ca un adult să revadă rezultatul
  înainte de a-l folosi cu copiii.

## Termeni de utilizare

Citește-i înainte de a folosi aplicația cu copii. Prin folosirea aplicației
accepți termenii de mai jos.

### 1. Ce este și ce nu este aplicația

Aplicația e un **instrument de asistență** pentru profesori și părinți. Nu
înlocuiește profesorul, programa școlară, manualul sau judecata unui adult.
Conținutul e generat automat de modele AI și poate fi **greșit, incomplet sau
nepotrivit**, chiar dacă pare corect și bine scris.

### 2. Supravegherea de către un adult este obligatorie

**Fiecare material trebuie citit și verificat de un adult înainte de a fi
arătat unui copil.** Aplicația nu e gândită pentru a fi folosită direct și
nesupravegheat de copii.

### 3. Uz local și personal

Aplicația e făcută pentru rulare **pe calculatorul tău**, în rețea locală.
Include un terminal de debug cu shell neîngrădit în container și un sandbox
Python care **nu** e izolare la nivel de mașină virtuală. Nu expune
porturile `8000` / `5173` pe internet și nu o rula ca serviciu public.

### 4. Datele tale

- Cheia API NVIDIA și celelalte setări (inclusiv un eventual token GitHub) se
  păstrează **local**, în `backend/data/settings.json`. Nu sunt trimise
  nicăieri în afară de serviciul căruia îi aparțin.
- Textul cererilor tale este trimis către **NVIDIA API Catalog** pentru
  generare și este supus termenilor NVIDIA. Nu introduce date personale ale
  copiilor (nume complete, adrese, date medicale, note individuale) în
  prompturi.
- Exporturile opționale (GitHub, OneDrive / PowerPoint Online) trimit fișierul
  generat către serviciul respectiv, doar la cererea ta explicită, folosind
  contul tău.

### 5. Drepturi de autor

Materialele generate le folosești pe răspunderea ta. Verifică înainte de
publicare sau distribuire, mai ales dacă rezultatul seamănă cu un text
existent. Nu încărca în aplicație materiale pe care nu ai dreptul să le
folosești.

### 6. Fără garanții

Aplicația e oferită „așa cum este”, fără nicio garanție. Autorii nu răspund
pentru erori de conținut, pierderi de fișiere, costuri la furnizorii externi
sau orice daune rezultate din folosire. Serviciile externe (NVIDIA, GitHub,
Microsoft) pot fi modificate sau oprite oricând, iar modelele AI pot fi
retrase — aplicația poate înceta să funcționeze fără preaviz.

### 7. Folosiri interzise

Nu folosi aplicația pentru a genera conținut violent, sexual, discriminatoriu,
înșelător, pentru teme de casă prezentate ca muncă proprie a elevului, pentru
evaluarea automată a copiilor fără validare umană, sau pentru orice scop
ilegal.

## Extinderi posibile

- Generare de imagini (modele NVIDIA de tip text-to-image) pentru slide-uri.
- Export audio (text-to-speech) pentru poveștile generate.
- Autentificare + istoric al materialelor generate per profesor.
- Memorii extrase automat din materialele generate (acum se scriu de mână).
- Un agent de fact-checking separat, cu căutare, pentru istorie și geografie.
- Build de producție pentru frontend (stagiu `nginx`) în loc de server-ul de
  dezvoltare Vite.
