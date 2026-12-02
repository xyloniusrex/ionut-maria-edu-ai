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

Interfața permite alegerea modelului NVIDIA folosit (vezi `backend/app/services/catalog.py`),
are o secțiune **Setări** pentru a salva cheia API, un prompt de stil
personalizat, un timeout pentru model și locul de salvare, și include un
**terminal de debug** (shell real, în browser) conectat direct la containerul
backend. Tema e întunecată (dark).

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
  de debug prin WebSocket (`/ws/terminal`, folosind `ptyprocess`).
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

## Terminalul de debug

Butonul „🖥️ Terminal debug” din interfață deschide un shell real (bash)
**în interiorul containerului backend**, util pentru:

- a verifica loguri / variabile de mediu,
- a testa manual cereri către NVIDIA API (`curl`, `python`),
- a inspecta fișierele generate.

⚠️ Este un shell neîngrădit (nu e sandbox) — gândit strict pentru dezvoltare
locală. Nu expune portul `8000` către internet fără autentificare în fața lui.

## Prompt personalizat (stil)

Din „⚙️ Setări” poți salva un prompt de stil (ex: „scrie cu multe emoji și
fraze foarte scurte”, „folosește rime”). Acesta e adăugat la fiecare cerere
**peste** prompt-ul de bază din `prompts.py` — nu îl înlocuiește, ca regulile
de siguranță/limbaj/vârstă să se aplice mereu, indiferent de stil.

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
- Build de producție pentru frontend (stagiu `nginx`) în loc de server-ul de
  dezvoltare Vite.
