import "@xterm/xterm/css/xterm.css";

import { FitAddon } from "@xterm/addon-fit";
import { Terminal } from "@xterm/xterm";
import { useEffect, useRef, useState } from "react";

import { fetchTerminalInfo, SkillInfo, SubjectProfile, TerminalInfo, terminalWebSocketUrl } from "../api";
import MemoriesPanel from "./MemoriesPanel";

interface Props {
  open: boolean;
  subjects: SubjectProfile[];
  skills: SkillInfo[];
  currentSubject?: string;
  currentGrade?: number;
}

/** The debug terminal: a real shell in the backend container, plus the
 * saved memories next to it.
 *
 * The shell is fish when the image has it, which is where the
 * autosuggestions and Tab completion come from — rendered by the shell
 * into the pty and arriving here as ordinary terminal output, so they also
 * work inside anything you run in the terminal. The connect hint comes
 * from GET /api/terminal rather than down the socket, which carries raw
 * pty bytes only (see backend/app/routers/terminal.py).
 *
 * Memories sit beside it because this is the other place a teacher is
 * already looking at what the system knows, and "the model should have
 * known that" is a thought you have while debugging. Same component as
 * the settings page's section — one implementation, two mounts.
 */
export default function TerminalPanel({ open, subjects, skills, currentSubject, currentGrade }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const termRef = useRef<Terminal | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const [info, setInfo] = useState<TerminalInfo | null>(null);
  const [showMemories, setShowMemories] = useState(true);

  // Fetched before the terminal mounts: the font size and the greeting are
  // both settings, and re-creating an xterm just to restyle it would drop
  // the session.
  useEffect(() => {
    if (!open) return;
    fetchTerminalInfo()
      .then((data) => {
        setInfo(data);
        setShowMemories(data.settings.show_memories);
      })
      .catch(() => setInfo(null));
  }, [open]);

  useEffect(() => {
    if (!open || !info || !containerRef.current || termRef.current) return;

    const term = new Terminal({
      convertEol: true,
      fontSize: info.settings.font_size,
      theme: { background: "#111226" },
    });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(containerRef.current);
    fit.fit();
    termRef.current = term;

    for (const line of info.greeting) term.writeln(line);
    term.writeln("");

    const ws = new WebSocket(terminalWebSocketUrl());
    wsRef.current = ws;

    ws.onmessage = (ev) => term.write(ev.data);
    ws.onclose = () => term.writeln("\r\n[conexiune terminal închisă]");
    ws.onerror = () => term.writeln("\r\n[eroare de conexiune la terminal]");

    term.onData((data) => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "input", data }));
      }
    });

    const resizeObserver = new ResizeObserver(() => {
      fit.fit();
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "resize", rows: term.rows, cols: term.cols }));
      }
    });
    resizeObserver.observe(containerRef.current);

    return () => {
      resizeObserver.disconnect();
      ws.close();
      term.dispose();
      termRef.current = null;
      wsRef.current = null;
    };
  }, [open, info]);

  if (!open) return null;

  return (
    <div className="terminal-panel">
      <div className="terminal-header">
        <span>
          Terminal de depanare — shell în containerul backend
          {info && <span className="hint terminal-shell-tag">{info.effective}</span>}
        </span>
        <button className="button-secondary button-small" onClick={() => setShowMemories((v) => !v)}>
          {showMemories ? "Ascunde memoriile" : "Memorii salvate"}
        </button>
      </div>
      <div className="terminal-split">
        <div className="terminal-body" ref={containerRef} />
        {showMemories && (
          <aside className="terminal-memories">
            <h4>🧠 Memorii salvate</h4>
            <p className="hint">
              Ce ține minte modelul la fiecare generare. Toate opțiunile sunt în Setări → Memorii
              salvate.
            </p>
            <MemoriesPanel
              subjects={subjects}
              skills={skills}
              currentSubject={currentSubject}
              currentGrade={currentGrade}
              compact
            />
          </aside>
        )}
      </div>
    </div>
  );
}
