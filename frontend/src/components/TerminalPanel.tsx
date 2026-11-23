import "@xterm/xterm/css/xterm.css";

import { FitAddon } from "@xterm/addon-fit";
import { Terminal } from "@xterm/xterm";
import { useEffect, useRef } from "react";

import { terminalWebSocketUrl } from "../api";

interface Props {
  open: boolean;
}

export default function TerminalPanel({ open }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const termRef = useRef<Terminal | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const fitRef = useRef<FitAddon | null>(null);

  useEffect(() => {
    if (!open || !containerRef.current || termRef.current) return;

    const term = new Terminal({
      convertEol: true,
      fontSize: 13,
      theme: { background: "#111226" },
    });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(containerRef.current);
    fit.fit();
    termRef.current = term;
    fitRef.current = fit;

    const ws = new WebSocket(terminalWebSocketUrl());
    wsRef.current = ws;

    ws.onopen = () => {
      term.writeln("Conectat la terminalul de debug al containerului backend.\r\n");
    };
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
  }, [open]);

  if (!open) return null;

  return (
    <div className="terminal-panel">
      <div className="terminal-header">🖥️ Terminal de debug (shell în containerul backend)</div>
      <div className="terminal-body" ref={containerRef} />
    </div>
  );
}
