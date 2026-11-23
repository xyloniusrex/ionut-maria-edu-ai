import { useState } from "react";

import { downloadUrl, Outline, Slide, saveEdit } from "../../api";
import { connectMicrosoft, getMicrosoftAccount, uploadToOneDrive } from "../../msAuth";
import SavedBadge from "../SavedBadge";

interface Props {
  outline: Outline;
  savedPath: string | null;
  displayPath: string | null;
}

function emptySlide(): Slide {
  return { heading: "", bullets: [""], notes: "" };
}

export default function PresentationEditor({ outline, savedPath, displayPath }: Props) {
  const [title, setTitle] = useState(outline.title);
  const [subtitle, setSubtitle] = useState(outline.subtitle || "");
  const [slides, setSlides] = useState<Slide[]>(outline.slides);
  const [path, setPath] = useState(savedPath);
  const [display, setDisplay] = useState(displayPath);
  const [status, setStatus] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [oneDriveStatus, setOneDriveStatus] = useState<string | null>(null);
  const [oneDriveUrl, setOneDriveUrl] = useState<string | null>(null);
  const [sendingOneDrive, setSendingOneDrive] = useState(false);

  function updateSlide(i: number, patch: Partial<Slide>) {
    setSlides((s) => s.map((slide, idx) => (idx === i ? { ...slide, ...patch } : slide)));
  }

  function setBulletsText(i: number, text: string) {
    updateSlide(i, { bullets: text.split("\n") });
  }

  function addSlide() {
    setSlides((s) => [...s, emptySlide()]);
  }

  function removeSlide(i: number) {
    setSlides((s) => s.filter((_, idx) => idx !== i));
  }

  async function handleSave() {
    if (!path) return;
    setSaving(true);
    setStatus(null);
    try {
      const cleanSlides = slides.map((s) => ({ ...s, bullets: s.bullets.filter((b) => b.trim()) }));
      const res = await saveEdit({
        path,
        content_type: "prezentare",
        outline: { title, subtitle, slides: cleanSlides },
      });
      setPath(res.saved_path);
      setDisplay(res.display_path);
      setStatus("✅ Fișierul .pptx a fost regenerat.");
    } catch (err: any) {
      setStatus(`⚠️ ${err.message}`);
    } finally {
      setSaving(false);
    }
  }

  async function handleSendToOneDrive() {
    if (!path) return;
    setSendingOneDrive(true);
    setOneDriveStatus(null);
    setOneDriveUrl(null);
    try {
      let account = await getMicrosoftAccount();
      if (!account) {
        account = await connectMicrosoft();
      }
      const fileRes = await fetch(downloadUrl(path));
      if (!fileRes.ok) throw new Error("Nu am putut citi fișierul .pptx salvat.");
      const blob = await fileRes.blob();
      const filename = path.split("/").pop() || "prezentare.pptx";
      const result = await uploadToOneDrive(filename, blob);
      setOneDriveUrl(result.webUrl);
      setOneDriveStatus("✅ Trimis în OneDrive.");
    } catch (err: any) {
      setOneDriveStatus(`⚠️ ${err.message || "Trimiterea către OneDrive a eșuat."}`);
    } finally {
      setSendingOneDrive(false);
    }
  }

  return (
    <div className="editor">
      <div className="field">
        <label>Titlu prezentare</label>
        <input value={title} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div className="field">
        <label>Subtitlu</label>
        <input value={subtitle} onChange={(e) => setSubtitle(e.target.value)} />
      </div>

      {slides.map((slide, i) => (
        <div className="slide-edit-card" key={i}>
          <div className="card-head">
            <strong>Slide {i + 1}</strong>
            <button className="button-secondary button-small" onClick={() => removeSlide(i)}>
              Șterge slide-ul
            </button>
          </div>
          <input
            placeholder="Titlu slide"
            value={slide.heading}
            onChange={(e) => updateSlide(i, { heading: e.target.value })}
          />
          <textarea
            rows={4}
            placeholder="Câte o idee pe linie"
            value={slide.bullets.join("\n")}
            onChange={(e) => setBulletsText(i, e.target.value)}
          />
          <input
            placeholder="Notițe pentru profesor (opțional)"
            value={slide.notes || ""}
            onChange={(e) => updateSlide(i, { notes: e.target.value })}
          />
        </div>
      ))}

      <div className="button-row">
        <button className="button-secondary" onClick={addSlide}>
          + Slide
        </button>
        <button onClick={handleSave} disabled={saving || !path}>
          {saving ? "Se regenerează..." : "💾 Regenerează .pptx"}
        </button>
        <button onClick={handleSendToOneDrive} disabled={sendingOneDrive || !path}>
          {sendingOneDrive ? "Se trimite..." : "📤 Trimite în OneDrive (PowerPoint Online)"}
        </button>
      </div>
      {oneDriveStatus && (
        <p className={oneDriveUrl ? "hint-ok" : "hint-error"}>
          {oneDriveStatus}{" "}
          {oneDriveUrl && (
            <a href={oneDriveUrl} target="_blank" rel="noreferrer">
              Deschide în PowerPoint Online →
            </a>
          )}
        </p>
      )}
      <SavedBadge savedPath={path} displayPath={display} status={status} />
    </div>
  );
}
