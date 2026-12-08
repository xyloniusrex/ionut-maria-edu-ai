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
are o pagină de **Setări** împărțită în unsprezece secțiuni (model și conexiune,
pedagogie, semnătură, materii, agenți, prezentări, lecții/povești/quiz, desene,
memorii, terminal, salvare și integrări) cu un câmp de căutare, și include un
**terminal de debug** (shell real, în browser, cu autocompletare în stil fish)
conectat direct la containerul backend. Tema e întunecată (dark).

Generarea se vede în timp real (streaming, cu buton de **⏹ Oprește**), orice
material generat poate fi editat direct în pagină și re-salvat, se salvează
automat pe `~/Desktop` al calculatorului tău, iar quiz-urile au un buton care
lansează o pagină interactivă separată pentru elevi.

Materialul generat nu e un punct final:

- **Ceri o modificare în clar** — „slide-ul 3 e prea greu pentru clasa a II-a”,
  „adaugă o întrebare despre scădere” — și un agent rescrie materialul,
  spunând ce a schimbat. Vezi
  [Modificări cerute în clar](#modificări-cerute-în-clar-întrebarea-de-după).
- **Muți și redimensionezi casetele** direct pe slide, cu mouse-ul, ca în
  PowerPoint. Vezi [Aranjarea slide-ului](#aranjarea-slide-ului-drag-and-drop).
- **Editezi direct structura** (JSON) a oricărui material, dacă e mai rapid așa
  sau dacă vrei să o dai altui program/agent.
- **Îți pui numele** pe ce generezi, o dată, în Setări → Semnătură.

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
  **Nu există un timp maxim de generare** — vezi
  [Fără timeout](#fără-timeout-o-generare-se-oprește-doar-manual).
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

### Căutarea automată de modele

Etichetele din catalog („răspunde”, „știe tool calls”) au fost măsurate de
mână și se strică repede: la o re-verificare, trei din nouă se schimbaseră,
inclusiv un model recomandat care începuse să nu mai răspundă deloc. Așa că
aplicația **măsoară singură**, pe cheia ta (`services/model_finder.py`):

1. ia lista live de la NVIDIA și sare peste ce nu e model de chat (embedding,
   guard, CLIP...);
2. pentru fiecare model rămas: îi trimite o întrebare scurtă și așteaptă primul
   token (25s) — prinde modelele care țin conexiunea deschisă fără să trimită
   nimic;
3. apoi, de două ori, „munca reală în mic”: o întrebare de quiz în română, cu
   promptul de sistem real al aplicației și bugetul real al agentului de
   întrebare, verificată mecanic — a venit tool call-ul, are forma corectă,
   răspunsul marcat la `7 + 5` chiar e 12, are diacritice, nu și-a consumat
   bugetul gândind.

Din modelele care trec tot, **modelul implicit** devine primul din catalog
(dacă nu ai ales tu unul în Setări), iar **modelul de rezervă** al agenților
devine cel marcat în catalog pentru asta (Nemotron 3 Ultra); doar dacă acela
nu trece, rezerva devine modelul care „gândește” cel mai puțin. Un model care a
picat la căutarea precedentă nu e promovat, chiar dacă de data asta trece: un
model mic marca `7 + 5 = 11` și a fost ales o dată doar pentru că a nimerit
răspunsul. Se recomandă doar modele din catalog
(alese de un om pentru conținut școlar): testul arată dacă un model
*funcționează*, nu cât de bine scrie pentru copii — la primul test, un model
mic de **programare** câștiga doar pentru că era cel mai rapid. Modelele noi
găsite apar în selector cu „găsit automat”, dar nu sunt alese singure.

Căutarea rulează singură când rezultatele lipsesc, sunt mai vechi de o
săptămână sau schimbi cheia, și oricând din **Setări → Model și conexiune →
🔎 Caută modele acum** (durează 2-4 minute; tabelul arată ce a ieșit pentru
fiecare model). Rezultatele stau în `backend/data/model_probe.json`. Pentru
verificările offline: `docker compose exec backend python tests/model_finder.py`.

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

Pe lângă acești agenți de generare există unul care nu scrie nimic de la
zero: **agentul de modificări**, cel care primește materialul deja făcut plus
ce ai cerut în clar și îl trimite înapoi schimbat — vezi
[Modificări cerute în clar](#modificări-cerute-în-clar-întrebarea-de-după).
E în aceeași listă, cu aceleași reglaje, pentru că e același fel de lucru: un
apel la model, cu un rol, un model și un buget.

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
pe modelul de rezervă — cel ales de [căutarea automată de
modele](#căutarea-automată-de-modele), sau Nemotron 3 Ultra dacă nu s-a făcut
încă nicio căutare — iar un pas care a eșuat de două ori la rând pornește direct cu el
pentru următoarele 3 minute. Pașii făcuți așa sunt marcați cu ↺ în interfață —
modelul ales de tine rămâne cel care scrie tot ce poate scrie, dar nu mai e
singura opțiune. Se poate opri din Setări → Agenți.

### Ce poți regla

Totul, din **Setări → Agenți**: pornit/oprit cu totul (atunci fiecare material
se face din exact un apel, ca înainte — de câteva ori mai rapid și mai ieftin,
dar vizibil mai sărac), câte apeluri în paralel, câte reîncercări, modelul de
rezervă, și care tipuri de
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
| Număr de slide-uri, Idei pe slide | Intervalele cerute modelului în prompt (bara din stânga poate cere un număr **exact** doar pentru o generare — vezi mai jos) |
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

### Un număr exact de slide-uri, pentru o singură generare

Setarea din „Prezentări” e un *interval* (implicit 5-7), pentru că așa are
modelul loc să împartă subiectul cum e firesc. Dar uneori ai nevoie de un
număr fix — ai 20 de minute, sau prezentarea trebuie să intre într-o oră
anume. De aceea bara din stânga are, pentru prezentări, câmpul **„Număr de
slide-uri”**: `Automat (după stil)` lasă intervalul în vigoare, iar
`Exact 6` îl fixează pentru generarea asta și numai pentru ea.

Tehnic, un număr exact e pur și simplu intervalul în care ambele capete sunt
egale (`slides_min = slides_max = 6`), fixat în `GenerateRequest.deck()`. Nu
e un al treilea câmp pe lângă interval, pentru că tot ce citește intervalul
mai departe — promptul arhitectului, limita la care se taie planul, linia
„N slide-uri (stil: X-Y)” din editor — funcționează atunci neschimbat.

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

## Modificări cerute în clar (întrebarea de după)

Un material care a ieșit 80% bun avea, până acum, două căi mai departe, și
ambele erau proaste: generezi din nou de la același subiect și pierzi și cele
80% care erau în regulă, sau repari fiecare slide de mână. Lipsea exact
lucrul pe care un profesor l-ar spune cu voce tare — „slide-ul 3 e prea greu
pentru ei” — așa că acum asta se și scrie, într-un câmp sub orice material
generat:

- „Slide 3 e prea greu pentru clasa a II-a.”
- „Adaugă un slide la final despre cum economisim apa.”
- „Scoate ultima întrebare și fă-o pe a doua mai grea.”
- „Explică «evaporare» mai simplu, cu un exemplu din bucătărie.”
- „Fă animația mai lentă și schimbă culorile în verde.”

Merge pentru toate cele cinci tipuri de material (prezentare, lecție,
poveste, quiz, animație). Trei lucruri sunt intenționat așa:

- **Nu se salvează nimic.** Agentul trimite înapoi materialul modificat,
  editorul îl aplică pe ecran, iar fișierul de pe disc se rescrie abia când
  apeși butonul de salvare al editorului. O modificare care a ieșit prost te
  costă o recitire, nu un fișier stricat.
- **Cererile se adună.** Fiecare cerere anterioară e trimisă din nou împreună
  cu următoarea, așa că „fă-l mai scurt” urmat de „acum adaugă un slide” nu
  anulează prima. (Materialele intermediare *nu* se trimit — ar arăta
  modelului mai multe versiuni contradictorii ale aceluiași lucru.)
- **Spune ce a schimbat.** Agentul întoarce o listă scurtă de modificări,
  afișată sub fiecare cerere — singura parte a unei revizuiri pe care o
  verifici mai repede decât recitind materialul.

Agentul primește materialul **întreg** în prompt și îl trimite **întreg**
înapoi, nu un „patch”. Varianta cu patch-uri („slide 3, punctul 2, înlocuiește
cu...”) pare mai ieftină, dar e mai fragilă: nu există un limbaj de patch pe
care un model să nu-l greșească subtil, iar rezultatul întreg trece prin exact
aceleași verificări ca un material generat de la zero.

Ce **nu** poate pierde, pentru că nici nu i se arată: pozițiile casetelor pe
care le-ai mutat tu și notițele profesorului despre care nu l-ai întrebat
nimic. Acelea sunt împerecheate înapoi după titlul slide-ului
(`services/refine.py`), ceea ce e și felul în care fiecare slide își păstrează
diagrama deja generată în loc să le piardă pe toate la fiecare modificare.

Rulează ca orice alt apel al aplicației, prin rolul **„Agent de modificări
(întrebarea de după)”** din Setări → Agenți: are propriul model, propria
temperatură (0.35 — mai mică decât la o primă scriere, pentru că i se cere să
schimbe un lucru și să lase restul în pace) și propriul buget de tokeni (cel
mai mare dintre toate rolurile, pentru că răspunsul e materialul întreg).
Dacă oprești rolul, câmpul de modificări îți spune exact asta.

Dacă răspunsul vine necitibil (modelul a consumat tot bugetul „gândind” și a
trimis altceva decât materialul — se întâmplă, e măsurat), cererea se încearcă
din nou automat, iar a doua încercare merge pe
[modelul de rezervă](#modelul-de-rezervă). Nu pierzi cererea pentru o
încercare nereușită.

### Structura materialului, direct (JSON)

Sub editorul de prezentări și cel de quiz-uri e un panou pliat, **„Codul
materialului (JSON)”**: exact obiectul pe care editorul îl salvează în fișier
și pe care îl citește agentul de modificări. Poate fi editat de mână, copiat
în altă parte, sau înlocuit cu altul lipit acolo.

Există pentru că editorul vizual și agentul de modificări pot exprima doar
ceea ce au fost construite să exprime, iar un material e, până la urmă, un
obiect JSON: nu e niciun motiv pentru care „schimbă ordinea slide-urilor 2 și
5, rescrie ambele titluri și mută caseta de text pe fiecare” să fie
imposibil doar pentru că nu există un buton pentru asta. E și ce face
materialul *scriptabil*: JSON-ul de acolo e tot contractul, deci îl poți da
unui alt program — sau unui alt agent, în altă fereastră — și lipi rezultatul
înapoi. Orice e lipit acolo e validat înainte să intre în editor (un quiz al
cărui răspuns corect arată în afara listei de variante e respins pe loc, nu
scris în fișier).

## Aranjarea slide-ului (drag and drop)

Pânza din editorul de prezentări nu mai e doar o previzualizare. Butonul
**„✥ Aranjează pozițiile”** de deasupra ei comută într-un mod în care
casetele se mută și se redimensionează cu mouse-ul, ca în PowerPoint:

- **tragi caseta** ca să o muți;
- **tragi unul din cele opt pătrățele** ca să o redimensionezi;
- **săgețile** o mișcă fin (cu `Shift` — de cinci ori mai mult), `Escape`
  deselectează;
- **„Resetează caseta” / „Resetează slide-ul”** readuc stilul casei.

Se pot muta: caseta de **titlu** și cea de **subtitlu** de pe slide-ul de
titlu, și caseta de **text** și cea de **diagramă** de pe fiecare slide de
conținut. Restul nu: banda colorată de sus, dunga de accent, insigna,
numărul din colț și petele decorative sunt *stilul casei* — sunt la fel pe
fiecare slide al fiecărei prezentări, și exact asta face ca o prezentare să
arate ca o singură prezentare. Slide-ul final nu are nimic de mutat, pentru
că fiecare cuvânt de pe el e scris de aplicație, nu de tine.

De ce un mod separat, și nu „click = selectează, încă un click = editează
textul” ca în PowerPoint: textul de pe pânză se editează în `<textarea>`-uri
reale, iar o tragere de mouse care începe înăuntrul unui textarea selectează
caractere — asta nu se poate repara din afară. Un comutator face mai mult
decât un gest deștept care pierde.

Pozițiile sunt în **inch**, aceeași unitate în care e construit fișierul, și
se salvează împreună cu prezentarea (câmpul `boxes` din structura
materialului). Se aplică pe loc și la **micșorarea automată a textului**: dacă
îngustezi caseta de text, editorul arată imediat mărimea mai mică la care
textul va fi scris în fișier. Aritmetica e în `frontend/src/slideArrange.ts`
(funcții pure, cu teste — `npm run test:arrange`) și e verificată din nou pe
server, în `pptx_builder.box_override`, pentru că structura materialului poate
fi editată și de mână, iar ce e scris acolo nu a trecut prin nicio manetă.

## Semnătura (numele tău pe materiale)

**Setări → 🖋️ Semnătură** — o dată, și apoi fiecare material generat e semnat:

| Câmp | Unde apare |
| --- | --- |
| Nume | Pe slide-ul de titlu și cel final, la finalul lecțiilor/poveștilor, și ca „Autor” în proprietățile fișierului `.pptx` |
| Titlu / funcție | Înaintea numelui („Prof. înv. primar Maria Ionuț”) |
| Școala | Pe un al doilea rând, mai mic, sub nume |
| Formulare | Textul dinaintea numelui (implicit „Material realizat de”) |
| Pe prezentări / Pe lecții și povești | Comutatoare separate — o prezentare arătată clasei vrea o semnătură, o fișă de lucru pe care scriu copiii de obicei nu |

Numele gol = **nicio semnătură, nicăieri** — o instalare nouă arată exact ca
înainte ca asta să existe, iar completarea numelui e singurul pas necesar.
Panoul arată semnătura **așa cum va fi scrisă**, asamblată de server
(`services/signature.py`), nu cele trei câmpuri separat: regulile după care se
leagă în una sau două linii nu se văd din formular.

Pe lecții și povești semnătura e pusă în text *înainte* să ajungă în editor,
nu la salvare — deci o vezi, și dacă o ștergi de acolo înainte să salvezi, nu
e pusă înapoi.

## Fără timeout: o generare se oprește doar manual

**Nu există nicio limită de timp.** O generare rulează cât îi trebuie — un
minut, cinci, mai mult dacă modelul are nevoie — și se termină în exact trei
feluri:

1. modelul termină materialul;
2. modelul (sau NVIDIA) dă o eroare;
3. apeși **⏹ Oprește**.

Nimic altceva. Nu mai există „timeout model”, nici „timeout per subagent”,
nici buget pentru pasul de după plan — nici ca setări, nici în cod. Clientul
HTTP către NVIDIA e construit explicit fără termen
(`nvidia_client.NO_TIMEOUT`), pentru că varianta „nu trimit nimic” a SDK-ului
înseamnă de fapt 600 de secunde.

De ce au dispărut, după trei runde de încercări de a le regla: un model lent
nu e un model care a eșuat, nimic din afara lui nu poate deosebi „merge, dar
încet” de „s-a blocat”, iar costul unei ghiceli greșite e că arunci o
generare pe care cineva o aștepta — de obicei la final, după ce toți agenții
au rulat deja. Persoana care se uită la ecran are informația pe care niciun
cronometru nu o are, și acum are și butonul.

Ce vine la pachet cu asta, pe față:

- **Lângă mesajul de progres e un cronometru** care numără tot timpul
  așteptării (nu doar pasul de după plan), iar după două minute și jumătate
  apare explicit un rând care spune că nu există timeout și că singurul lucru
  care oprește generarea e butonul.
- **⏹ Oprește chiar oprește lucrul**, nu doar afișarea: butonul anulează
  cererea HTTP, serverul vede deconectarea, iar pipeline-ul e anulat cu ea
  (vezi `finally`-ul din `_finalize_with_progress` și linia
  „post-processing cancelled after Ns” din log). Altfel ar rămâne o duzină de
  apeluri la model rulând pentru nimeni.
- **Un model marcat „(nu răspunde)” în selector nu mai eșuează singur.** Astea
  nu returnează o eroare curată — țin conexiunea deschisă și nu trimit nimic
  — deci cu ele generarea așteaptă până o oprești tu. Eticheta din selector e
  singurul avertisment care există, și de aceea e acum mai importantă decât
  era (vezi `services/catalog.py`).

Singurul termen rămas în aplicație nu are legătură cu generarea: lista de
modele, cerută la încărcarea paginii, are 12 secunde — nu poate întrerupe
nimic ce aștepți, iar fără el un apel blocat ar lăsa selectorul gol pentru
totdeauna, fără nimic de reîncercat. (Separat, sandbox-ul în care rulează
codul scris de model are propriile limite de CPU/memorie/timp — acelea sunt
o graniță de securitate, nu un timeout de generare.)

### Când ceva eșuează, scrie în log

Până acum, o generare eșuată lăsa în fereastra cu `docker compose up` exact
un `200 OK` — pentru că eroarea călătorește *înăuntrul* răspunsului NDJSON,
nu ca un cod HTTP. Acum fiecare eroare se scrie și în log, cu codul ei și cu
detaliul, iar nivelul de log al aplicației e configurat în `app/main.py` (fără
el, fiecare `logger.info` din aplicație era scris și apoi aruncat — inclusiv
liniile care explică de ce un slide a ieșit mai sărac).

Și, legat: o eroare din codul aplicației nu mai e raportată ca eroare NVIDIA.
Catch-all-ul final răspundea „Apelul către API-ul NVIDIA a eșuat” pentru
*orice* excepție neprevăzută, inclusiv pentru un banal `NameError` din codul
nostru — ceea ce trimite pe toată lumea să verifice cheia API și rețeaua, în
timp ce vina stă într-un fișier editat acum zece minute. Acum se uită de unde
vine excepția: din SDK-ul NVIDIA sau din transportul lui înseamnă
`E_UPSTREAM_ERROR`; orice altceva e `E_INTERNAL`, o spune pe față, și se
scrie în log cu traceback complet.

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
