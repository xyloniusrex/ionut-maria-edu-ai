"""Which shell the debug terminal runs, and the profile it runs with.

The terminal used to spawn `$SHELL` or `/bin/bash` and nothing else, which
meant no completion worth the name: bash's default Tab completion in a
bare container completes filenames and little else, and there is no
history to complete *from* on a freshly created container.

fish fixes both, and it fixes them server-side, which matters: its
autosuggestions (the greyed-out completion of the rest of the line,
accepted with →) and its Tab completion are rendered by the shell itself
into the pty, so xterm.js in the browser gets them for free — no
client-side line editor that would then fight with every interactive
program run inside the terminal.

What is left is making the suggestions actually useful on a container
nobody has typed in yet. An empty history suggests nothing, so this module
seeds one with the commands this project is actually debugged with (check
the saved settings, hit the health endpoint, list what landed on the
Desktop, probe the NVIDIA catalog), and installs a small `config.fish`
with the same commands as abbreviations. From the first keystroke, typing
`cu` suggests the curl that lists the models.

Both are written once, only if missing, so a teacher who edits either one
keeps their version.
"""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)

# Looked up on PATH, in preference order for the "auto" setting.
_CANDIDATES = {
    "fish": "fish",
    "bash": "bash",
}

HOME = Path.home()
FISH_CONFIG = HOME / ".config" / "fish" / "config.fish"
FISH_HISTORY = HOME / ".local" / "share" / "fish" / "fish_history"

# The commands worth having in history on a fresh container — each one is
# something this app is actually debugged with, so fish's autosuggestion
# has something real to offer from the first character typed.
SEED_HISTORY: List[str] = [
    "curl -s localhost:8000/api/health",
    "curl -s localhost:8000/api/models | python -m json.tool | head -40",
    "curl -s localhost:8000/api/settings | python -m json.tool | head -60",
    "python -m json.tool /app/data/settings.json",
    "ls -la /host-desktop",
    "ls -la /app/data",
    "python -c \"from app.services import catalog; print(catalog.DEFAULT_MODEL_ID)\"",
    "python -c \"from app.services import agents; print([r.id for r in agents.ROLES])\"",
    "python -c \"from app.services import subjects; print([p.id for p in subjects.PROFILES])\"",
    "python -c \"from app.services import memories; print(memories.all_memories())\"",
    "env | grep -i nvidia",
    "df -h /tmp",
]

_CONFIG_FISH = """# Generat automat de Asistent Educațional AI (app/services/shell_profile.py).
# Îl poți edita liniștit — nu e rescris dacă există deja.

set -g fish_greeting ""

# Scurtături pentru depanarea acestei aplicații. Scrie scurtătura și apasă
# space ca să se extindă în comanda întreagă (abbr), sau folosește
# sugestia gri a lui fish și apasă → ca să o accepți.
abbr -a -- health 'curl -s localhost:8000/api/health'
abbr -a -- models 'curl -s localhost:8000/api/models | python -m json.tool | head -40'
abbr -a -- conf 'python -m json.tool /app/data/settings.json'
abbr -a -- desktop 'ls -la /host-desktop'
abbr -a -- roles 'python -c "from app.services import agents; print([r.id for r in agents.ROLES])"'
abbr -a -- mem 'python -c "from app.services import memories; print(memories.all_memories())"'

function edu-help --description 'Comenzile utile pentru depanarea acestei aplicații'
    echo "health   - verifică dacă backend-ul răspunde"
    echo "models   - lista de modele (curată + live)"
    echo "conf     - setările salvate (data/settings.json)"
    echo "desktop  - ce s-a salvat pe Desktop-ul tău"
    echo "roles    - agenții înregistrați"
    echo "mem      - memoriile salvate"
    echo ""
    echo "Autocompletare: scrie începutul unei comenzi folosite înainte și"
    echo "apasă → (sau Ctrl-F) ca să accepți sugestia gri. Tab arată toate"
    echo "variantele."
end
"""


def available_shells() -> List[str]:
    """Which of the candidate shells this image actually has."""
    return [name for name, binary in _CANDIDATES.items() if shutil.which(binary)]


def resolve(setting: str) -> Tuple[str, str, Optional[str]]:
    """(executable path, shell id, warning) for the configured preference.

    "auto" prefers fish and silently falls back to bash. An explicit
    choice that isn't installed also falls back, but says so — that is the
    case worth a message, since the teacher asked for something specific
    and is getting something else (see errors.E_SHELL_MISSING)."""
    available = available_shells()
    warning = None

    if setting in _CANDIDATES and setting in available:
        chosen = setting
    elif setting in _CANDIDATES and setting not in available:
        chosen = available[0] if available else "sh"
        warning = (
            f"Shell-ul „{setting}” nu este instalat în container; se folosește „{chosen}”. "
            "Reconstruiește imaginea (docker compose build backend) pentru a-l instala."
        )
    else:  # "auto", or anything unknown
        chosen = available[0] if available else "sh"

    path = shutil.which(_CANDIDATES.get(chosen, chosen)) or "/bin/sh"
    return path, chosen, warning


def _write_if_missing(path: Path, content: str) -> bool:
    if path.exists():
        return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return True
    except OSError:
        logger.info("could not write shell profile at %s", path, exc_info=True)
        return False


def _history_yaml(commands: List[str]) -> str:
    """fish's own history format (fish 3.x): a flat list of `- cmd:` /
    `when:` pairs. Written directly rather than through `fish -c 'history
    append'` because that would need a running interactive session, which
    is exactly what we are setting up."""
    now = int(time.time())
    lines = []
    for offset, command in enumerate(reversed(commands)):
        lines.append(f"- cmd: {command}")
        lines.append(f"  when: {now - offset * 60}")
    return "\n".join(lines) + "\n"


def ensure_profile(shell_id: str, seed_history: bool) -> None:
    """Installs the config (and optionally the seeded history) for `shell_id`,
    if they are not already there. Never raises: a read-only HOME means a
    plainer terminal, not a failed connection."""
    if shell_id != "fish":
        return
    _write_if_missing(FISH_CONFIG, _CONFIG_FISH)
    if seed_history:
        _write_if_missing(FISH_HISTORY, _history_yaml(SEED_HISTORY))


def greeting(shell_id: str, warning: Optional[str]) -> List[str]:
    """The lines the terminal prints on connect. Written here, next to the
    profile it describes, so the hint and the keybinding can never drift
    apart."""
    lines = ["Terminal de depanare — shell în containerul backend."]
    if shell_id == "fish":
        lines.append(
            "fish: scrie începutul unei comenzi și apasă → (sau Ctrl-F) ca să accepți sugestia gri; "
            "Tab arată toate variantele. „edu-help” listează scurtăturile proiectului."
        )
    else:
        lines.append(f"Shell: {shell_id}. Tab completează; fără sugestii automate (vezi Setări → Terminal).")
    if warning:
        lines.append(f"⚠ {warning}")
    return lines


def info(setting: str) -> dict:
    """What the Settings UI shows for the terminal section."""
    _path, chosen, warning = resolve(setting)
    return {"available": available_shells(), "effective": chosen, "warning": warning}
