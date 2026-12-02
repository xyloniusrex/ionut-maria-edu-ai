import { useState } from "react";

import { saveEdit } from "../../api";
import ExportActions from "../ExportActions";

interface Props {
  source: string;
  gifDataUri: string;
  savedPath: string | null;
  displayPath: string | null;
}

export default function AnimationEditor({ source, gifDataUri, savedPath, displayPath }: Props) {
  const [code, setCode] = useState(source);
  const [gif, setGif] = useState(gifDataUri);
  const [path, setPath] = useState(savedPath);
  const [display, setDisplay] = useState(displayPath);
  const [status, setStatus] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  async function handleRegenerate() {
    if (!path) return;
    setRunning(true);
    setStatus(null);
    try {
      const res = await saveEdit({ path, content_type: "animatie", source: code });
      setPath(res.saved_path);
      setDisplay(res.display_path);
      if (res.source !== undefined) setCode(res.source);
      if (res.gif_data_uri) setGif(res.gif_data_uri);
      setStatus("Animația a fost regenerată în sandbox și salvată.");
    } catch (err: any) {
      setStatus(err.message);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="editor animation-editor">
      <p className="hint">
        Codul rulează într-un sandbox izolat (utilizator fără privilegii, limite de CPU/memorie,
        fără acces la alte fișiere) ca să producă fișierul GIF de mai jos.
      </p>
      <div className="animation-editor-grid">
        <div>
          <label className="editor-label">Cod Python (matplotlib)</label>
          <textarea
            className="editor-textarea editor-code"
            rows={18}
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
          <div className="button-row">
            <button onClick={handleRegenerate} disabled={running || !path}>
              {running ? "Se rulează în sandbox..." : "Regenerează animația"}
            </button>
          </div>
        </div>
        <div>
          <label className="editor-label">Preview</label>
          <div className="preview-animation">
            {gif ? (
              <img src={gif} alt="Animație educațională" className="animation-gif" />
            ) : (
              <p className="hint">Nicio animație generată încă.</p>
            )}
          </div>
        </div>
      </div>
      <ExportActions artifact={{ path, displayPath: display, kind: "animation" }} status={status} />
    </div>
  );
}
