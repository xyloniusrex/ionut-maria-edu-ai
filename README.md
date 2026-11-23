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

## Pornire rapidă

1. Clonează repo-ul și intră în folder:

   ```bash
   git clone https://github.com/xyloniusrex/ionut-maria-edu-ai.git
   cd ionut-maria-edu-ai
   ```

2. Ia o cheie API gratuită de pe [build.nvidia.com](https://build.nvidia.com)
   (cont NVIDIA, apoi "Get API Key" la orice model).
3. Pornește totul cu Docker (necesită Docker + Docker Compose; nu e nevoie de
   `.env` — cheia se poate salva din interfață):

   ```bash
   docker compose up --build
   ```

4. Deschide `http://localhost:5173` în browser, apasă „⚙️ Setări” și
   salvează cheia API acolo.

Fișierele generate se salvează automat pe `~/Desktop` al calculatorului tău —
`docker-compose.yml` montează acel folder în container ca să poată scrie
direct acolo (vezi secțiunea „Siguranța conținutului” mai jos).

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

## Extinderi posibile

- Generare de imagini (modele NVIDIA de tip text-to-image) pentru slide-uri.
- Export audio (text-to-speech) pentru poveștile generate.
- Autentificare + istoric al materialelor generate per profesor.
- Build de producție pentru frontend (stagiu `nginx`) în loc de server-ul de
  dezvoltare Vite.
