"""Saves generated materials to disk, inside the host's ~/Desktop.

docker-compose bind-mounts the host's ~/Desktop read-write at /host-desktop,
so files written here show up directly on the teacher's real desktop without
needing the in-browser download button. The save location is deliberately
scoped to Desktop (not the whole home directory) to keep the blast radius of
the already-unauthenticated debug terminal (see routers/terminal.py) small —
the "editable in settings" subfolder can only point *inside* that mount.
"""

import re
import time
from pathlib import Path
from typing import Optional

DESKTOP_ROOT = Path("/host-desktop").resolve()


def _slugify(text: str, max_len: int = 40) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    text = re.sub(r"[\s_-]+", "-", text).strip("-")
    return (text or "material")[:max_len]


def resolve_save_dir(subfolder: Optional[str]) -> Path:
    """Resolve the configured subfolder to a directory under ~/Desktop,
    refusing to let `..` or an absolute path escape the mount."""
    subfolder = (subfolder or "").strip().strip("/\\")
    target = (DESKTOP_ROOT / subfolder).resolve() if subfolder else DESKTOP_ROOT
    if target != DESKTOP_ROOT and DESKTOP_ROOT not in target.parents:
        raise ValueError("Subfolder invalid — trebuie să fie în interiorul Desktop-ului.")
    target.mkdir(parents=True, exist_ok=True)
    if target != DESKTOP_ROOT:
        # The backend runs as root inside the container; without this, a
        # subfolder it creates on the host's real ~/Desktop would end up
        # owned by root with no write bit for the actual desktop user.
        try:
            target.chmod(0o777)
        except OSError:
            pass
    return target


def display_path(path: Path) -> str:
    """Human-friendly, host-meaningful rendering of a saved path."""
    try:
        rel = path.resolve().relative_to(DESKTOP_ROOT)
        return "~/Desktop" if str(rel) == "." else f"~/Desktop/{rel}"
    except ValueError:
        return str(path)


def ensure_within_root(path: Path) -> Path:
    resolved = path.resolve()
    if resolved != DESKTOP_ROOT and DESKTOP_ROOT not in resolved.parents:
        raise ValueError("Calea nu este în interiorul Desktop-ului montat.")
    return resolved


def save_file(subfolder: Optional[str], topic: str, skill_id: str, extension: str, data: bytes) -> Path:
    directory = resolve_save_dir(subfolder)
    timestamp = time.strftime("%Y%m%d-%H%M%S")
    filename = f"{_slugify(topic)}_{skill_id}_{timestamp}.{extension}"
    path = directory / filename
    path.write_bytes(data)
    relax_perms(path)
    return path


def skill_id_from_filename(filename: str) -> Optional[str]:
    """Best-effort recovery of the skill id encoded in a filename produced
    by `save_file` (`<slug>_<skill_id>_<timestamp>.<ext>`) — used when a
    plugin is run on an already-saved file and needs to know what produced
    it. Returns None if the name doesn't match that shape (e.g. a file a
    teacher renamed by hand)."""
    stem = Path(filename).stem
    parts = stem.rsplit("_", 2)
    if len(parts) != 3:
        return None
    return parts[1]


def relax_perms(path: Path) -> None:
    """Make a root-written file editable/deletable by the host desktop
    user too (the backend container runs as root)."""
    try:
        path.chmod(0o666)
    except OSError:
        pass
