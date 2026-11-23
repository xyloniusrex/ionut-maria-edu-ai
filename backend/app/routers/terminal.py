import asyncio
import codecs
import json
import os

import ptyprocess
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/ws/terminal")
async def terminal_ws(websocket: WebSocket):
    """A real debug shell inside the backend container, streamed to the
    browser via xterm.js. Intended for local development only — the whole
    point is to let you poke around the container (check logs, curl the
    NVIDIA API, inspect generated files), so it intentionally does not
    sandbox the shell itself. Do not expose this port to the public internet.
    """
    await websocket.accept()

    shell = os.environ.get("SHELL", "/bin/bash")
    proc = ptyprocess.PtyProcessUnicode.spawn([shell], dimensions=(24, 80))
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
