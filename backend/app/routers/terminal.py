import asyncio
import codecs
import json
import logging
import os

import ptyprocess
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..config import settings
from ..services import settings_store, shell_profile

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/api/terminal")
def terminal_info():
    """What shell the terminal will actually run, and what this image has
    available — so the UI can say "fish isn't installed, rebuild the
    image" instead of the teacher wondering why there are no
    autosuggestions."""
    config = settings_store.get_terminal_settings()
    info = shell_profile.info(config["shell"])
    return {
        "settings": config,
        **info,
        # The lines the client prints before connecting. Sent over HTTP
        # rather than down the websocket on purpose: the websocket carries
        # raw pty bytes, and mixing control messages into that stream
        # means guessing whether a chunk starting with "{" is JSON or
        # something a program inside the shell printed.
        "greeting": shell_profile.greeting(info["effective"], info["warning"]),
    }


@router.websocket("/ws/terminal")
async def terminal_ws(websocket: WebSocket):
    """A real debug shell inside the backend container, streamed to the
    browser via xterm.js. Intended for local development only — the whole
    point is to let you poke around the container (check logs, curl the
    NVIDIA API, inspect generated files), so it intentionally does not
    sandbox the shell itself. Do not expose this port to the public internet.

    Browsers do not apply CORS to websockets, so without the Origin check
    below any page the teacher visits could open this socket and get a
    root shell. Browsers always send a truthful Origin on a websocket
    handshake; a missing one means a non-browser client, which is refused
    too — anything on this machine that can run one can already open a
    shell with `docker compose exec`.

    The shell is fish when the image has it (Settings -> Terminal), for
    its autosuggestions and completion: both are rendered by the shell
    into the pty, so they arrive in the browser as plain terminal output
    and work with every program run inside the terminal. See
    `services/shell_profile.py` for the profile and the seeded history
    that make those suggestions useful on a fresh container.
    """
    origin = (websocket.headers.get("origin") or "").rstrip("/")
    if origin not in settings.origins:
        logger.warning("refused terminal websocket from origin %r", origin or "(none)")
        # Closing before accept() rejects the handshake with HTTP 403.
        await websocket.close(code=1008)
        return

    await websocket.accept()

    config = settings_store.get_terminal_settings()
    shell_path, shell_id, _warning = shell_profile.resolve(config["shell"])
    shell_profile.ensure_profile(shell_id, bool(config["seed_history"]))

    env = dict(os.environ)
    # A dumb TERM is how a shell decides not to draw its own suggestions;
    # xterm.js is a real 256-color terminal, so say so.
    env.setdefault("TERM", "xterm-256color")
    env["SHELL"] = shell_path

    proc = ptyprocess.PtyProcessUnicode.spawn([shell_path], dimensions=(24, 80), env=env)
    # spawn() doesn't accept codec_errors, so swap in a lenient decoder —
    # a stray non-utf8 byte from a shell program shouldn't kill the session.
    proc.codec_errors = "replace"
    proc.decoder = codecs.getincrementaldecoder(proc.encoding)(errors="replace")

    loop = asyncio.get_event_loop()
    stop = asyncio.Event()

    async def pump_output():
        while not stop.is_set():
            try:
                data = await loop.run_in_executor(None, proc.read, 4096)
            except EOFError:
                break
            if not data:
                break
            try:
                await websocket.send_text(data)
            except Exception:
                break

    reader_task = asyncio.create_task(pump_output())

    # No greeting is written here: this socket carries raw pty output in
    # both directions, and the connect message belongs to GET /api/terminal
    # (which the client prints itself) rather than mixed into that stream.

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue

            msg_type = msg.get("type")
            if msg_type == "input":
                proc.write(msg.get("data", ""))
            elif msg_type == "resize":
                rows = int(msg.get("rows", 24))
                cols = int(msg.get("cols", 80))
                try:
                    proc.setwinsize(rows, cols)
                except Exception:
                    pass
    except WebSocketDisconnect:
        pass
    finally:
        stop.set()
        reader_task.cancel()
        try:
            proc.terminate(force=True)
        except Exception:
            pass
