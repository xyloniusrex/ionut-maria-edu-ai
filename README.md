# Asistent Educațional AI 🌈

Aplicație web pentru profesori/părinți care generează, cu ajutorul modelelor
AI de pe [NVIDIA API Catalog](https://build.nvidia.com), materiale educaționale
în limba română pentru elevii din clasele 0-IV:

- **Lecții** — explicații scurte, pe înțelesul copiilor
- **Povești** — povești educative cu personaje simpatice
- **Quiz-uri** — întrebări cu variante de răspuns, cu explicații
- **Prezentări PowerPoint** — fișier `.pptx` generat automat, cu design colorat
- **Animații** — mini-animații HTML/SVG explicative, afișate direct în pagină

Interfața permite alegerea modelului NVIDIA folosit (vezi `backend/app/services/catalog.py`)
și include un **terminal de debug** (shell real, în browser) conectat direct
la containerul backend.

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

1. Ia o cheie API gratuită de pe [build.nvidia.com](https://build.nvidia.com)
   (cont NVIDIA, apoi "Get API Key" la orice model).
2. Copiază `.env.example` în `.env` și completează `NVIDIA_API_KEY`:

   ```bash
   cp .env.example .env
   ```

3. Pornește totul:

   ```bash
   docker compose up --build
   ```

4. Deschide `http://localhost:5173` în browser.

Backend-ul rulează pe `:8000` (cu `--reload`, așa că editările din
`backend/app` se reflectă live), frontend-ul pe `:5173` (hot reload Vite).

## Modele disponibile

Lista curată din `backend/app/services/catalog.py` include Llama 3.1 (8B/70B),
Nemotron 70B, Mixtral 8x22B, Gemma 2 27B și Qwen2.5 72B — toate accesibile
prin același endpoint NVIDIA. `GET /api/models` încearcă și să afișeze ce
modele sunt efectiv disponibile pentru cheia ta API (`live_available`).
Poți adăuga oricând alt model NVIDIA în listă, atât timp cât respectă
endpoint-ul compatibil OpenAI.

## Terminalul de debug

Butonul „🖥️ Terminal debug” din interfață deschide un shell real (bash)
**în interiorul containerului backend**, util pentru:

- a verifica loguri / variabile de mediu,
- a testa manual cereri către NVIDIA API (`curl`, `python`),
- a inspecta fișierele generate.

⚠️ Este un shell neîngrădit (nu e sandbox) — gândit strict pentru dezvoltare
locală. Nu expune portul `8000` către internet fără autentificare în fața lui.

## Siguranța conținutului

- Toate prompturile (`backend/app/services/prompts.py`) instruiesc modelul să
  scrie exclusiv în română, cu vocabular simplu, ton cald, fără conținut
  violent sau înfricoșător, și exemple din viața de zi cu zi a copiilor.
- Animațiile generate sunt redate într-un `<iframe sandbox="allow-scripts">`
  (fără `allow-same-origin`), și HTML-ul e trecut printr-o curățare de bază
  (`animation_builder.py`) care elimină `<script src=...>`, `<iframe>`,
  `<link>` și handler-e `on*=` inline, înainte de a ajunge în pagină.
- Tot conținutul e generat de AI — recomandăm ca un adult să revadă rezultatul
  înainte de a-l folosi cu copiii.

## Extinderi posibile

- Generare de imagini (modele NVIDIA de tip text-to-image) pentru slide-uri.
- Export audio (text-to-speech) pentru poveștile generate.
- Autentificare + istoric al materialelor generate per profesor.
- Build de producție pentru frontend (stagiu `nginx`) în loc de server-ul de
  dezvoltare Vite.
