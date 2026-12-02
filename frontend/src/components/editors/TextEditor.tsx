import { useState } from "react";

import { ContentType, Illustration, saveEdit } from "../../api";
import ExportActions from "../ExportActions";

interface Props {
  text: string;
  illustration?: Illustration | null;
  contentType: ContentType;
  savedPath: string | null;
  displayPath: string | null;
}

export default function TextEditor({ text, illustration, contentType, savedPath, displayPath }: Props) {
  const [value, setValue] = useState(text);
  const [path, setPath] = useState(savedPath);
  const [display, setDisplay] = useState(displayPath);
  const [status, setStatus] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function handleSave() {
    if (!path) return;
    setSaving(true);
    setStatus(null);
    try {
      const res = await saveEdit({ path, content_type: contentType, text: value });
      setPath(res.saved_path);
      setDisplay(res.display_path);
      setStatus("Salvat.");
    } catch (err: any) {
      setStatus(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="editor">
      {illustration && (
        <div className="text-illustration">
          <img src={illustration.data_uri} alt={illustration.title || "Ilustrație generată"} />
          {illustration.title && <p className="hint">{illustration.title}</p>}
        </div>
      )}
      <textarea
        className="editor-textarea"
        rows={16}
        value={value}
        onChange={(e) => setValue(e.target.value)}
      />
      <div className="button-row">
        <button onClick={handleSave} disabled={saving || !path}>
          {saving ? "Se salvează..." : "Salvează modificările"}
        </button>
      </div>
      <ExportActions artifact={{ path, displayPath: display, kind: "text" }} status={status} />
    </div>
  );
}
