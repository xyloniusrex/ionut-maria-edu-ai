import { useState } from "react";

import { Outline, PresentationTheme, Slide, saveEdit } from "../../api";
import ExportActions from "../ExportActions";

interface Props {
  outline: Outline;
  diagrams?: (string | null)[];
  theme?: PresentationTheme;
  savedPath: string | null;
  displayPath: string | null;
}

// Matches services/pptx_theme.py's "general" fallback — used only when a
// result predates this field or the theme pick failed for some reason.
const FALLBACK_THEME: PresentationTheme = {
  primary: "#3F37C9",
  accent: "#FFB800",
  dark: "#1A1A2E",
  motif: "general",
  label: "General",
};

function emptySlide(): Slide {
  return { heading: "", bullets: [""], notes: "" };
}

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.replace("#", "");
  return [parseInt(clean.slice(0, 2), 16), parseInt(clean.slice(2, 4), 16), parseInt(clean.slice(4, 6), 16)];
}

function mixHex(hex: string, target: [number, number, number], pct: number): string {
  const [r, g, b] = hexToRgb(hex);
  const mixed = [r, g, b].map((c, i) => Math.round(c + (target[i] - c) * pct));
  return "#" + mixed.map((c) => Math.max(0, Math.min(255, c)).toString(16).padStart(2, "0")).join("");
}

// Mirrors services/pptx_theme.py's shade()/tint() — same math, so the
// canvas preview's gradients/accents match the real .pptx output.
function shadeHex(hex: string, pct: number): string {
  return mixHex(hex, [0, 0, 0], pct);
}

function tintHex(hex: string, pct: number): string {
  return mixHex(hex, [255, 255, 255], pct);
}

export default function PresentationEditor({ outline, diagrams, theme, savedPath, displayPath }: Props) {
  const t = theme || FALLBACK_THEME;
  const [title, setTitle] = useState(outline.title);
  const [subtitle, setSubtitle] = useState(outline.subtitle || "");
  const [slides, setSlides] = useState<Slide[]>(outline.slides);
  const [slideImages, setSlideImages] = useState<(string | null)[]>(
    diagrams && diagrams.length === outline.slides.length ? diagrams : outline.slides.map(() => null)
  );
  const [selected, setSelected] = useState<number>(outline.slides.length > 0 ? 1 : 0);
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [path, setPath] = useState(savedPath);
  const [display, setDisplay] = useState(displayPath);
  const [status, setStatus] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const closingIndex = slides.length + 1;

  function updateSlide(i: number, patch: Partial<Slide>) {
    setSlides((s) => s.map((slide, idx) => (idx === i ? { ...slide, ...patch } : slide)));
  }

  function updateBullet(i: number, bi: number, text: string) {
    setSlides((s) =>
      s.map((slide, idx) => (idx === i ? { ...slide, bullets: slide.bullets.map((b, j) => (j === bi ? text : b)) } : slide))
    );
  }

  function addBullet(i: number) {
    setSlides((s) => s.map((slide, idx) => (idx === i ? { ...slide, bullets: [...slide.bullets, ""] } : slide)));
  }

  function removeBullet(i: number, bi: number) {
    setSlides((s) =>
      s.map((slide, idx) => (idx === i ? { ...slide, bullets: slide.bullets.filter((_, j) => j !== bi) } : slide))
    );
  }

  function addSlide() {
    setSelected(slides.length + 1);
    setSlides((s) => [...s, emptySlide()]);
    setSlideImages((d) => [...d, null]);
  }

  function removeSlide(i: number) {
    setSlides((s) => s.filter((_, idx) => idx !== i));
    setSlideImages((d) => d.filter((_, idx) => idx !== i));
    setSelected((sel) => {
      if (sel === i + 1) return Math.max(0, i);
      if (sel > i + 1) return sel - 1;
      return sel;
    });
  }

  function moveSlide(from: number, to: number) {
    if (from === to || from < 0 || to < 0 || from >= slides.length || to >= slides.length) return;
    setSlides((s) => {
      const copy = [...s];
      const [item] = copy.splice(from, 1);
      copy.splice(to, 0, item);
      return copy;
    });
    setSlideImages((d) => {
      const copy = [...d];
      const [item] = copy.splice(from, 1);
      copy.splice(to, 0, item);
      return copy;
    });
    setSelected(to + 1);
  }

  function handleDrop(targetIndex: number) {
    if (dragIndex !== null) moveSlide(dragIndex, targetIndex);
    setDragIndex(null);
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
      // apply_edit rebuilds the .pptx from the outline alone — diagrams
      // aren't regenerated on a manual save (see skills/prezentare.py), so
      // the preview must stop showing them too, or it would lie about
      // what the saved file actually contains.
      setSlideImages(cleanSlides.map(() => null));
      setStatus("Fișierul .pptx a fost regenerat (fără diagrame — acestea se generează doar la o generare nouă).");
    } catch (err: any) {
      setStatus(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="editor presentation-editor">
      <div className="slide-canvas-wrap">
        <div className="slide-thumb-rail">
          <button
            type="button"
            className={`slide-thumb slide-thumb-cover ${selected === 0 ? "active" : ""}`}
            style={{ background: `linear-gradient(135deg, ${t.primary}, ${shadeHex(t.primary, 0.5)})` }}
            onClick={() => setSelected(0)}
          >
            Titlu
          </button>

          {slides.map((slide, i) => (
            <div
              key={i}
              draggable
              onDragStart={() => setDragIndex(i)}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => handleDrop(i)}
              onDragEnd={() => setDragIndex(null)}
              className={`slide-thumb ${selected === i + 1 ? "active" : ""} ${dragIndex === i ? "dragging" : ""}`}
              onClick={() => setSelected(i + 1)}
            >
              <div className="slide-thumb-band" style={{ background: t.primary }} />
              <div className="slide-thumb-label">
                {i + 1}. {slide.heading || "(fără titlu)"}
              </div>
              <div className="slide-thumb-actions">
                <button
                  type="button"
                  className="slide-thumb-move"
                  title="Mută mai sus"
                  disabled={i === 0}
                  onClick={(e) => {
                    e.stopPropagation();
                    moveSlide(i, i - 1);
                  }}
                >
                  ↑
                </button>
                <button
                  type="button"
                  className="slide-thumb-move"
                  title="Mută mai jos"
                  disabled={i === slides.length - 1}
                  onClick={(e) => {
                    e.stopPropagation();
                    moveSlide(i, i + 1);
                  }}
                >
                  ↓
                </button>
                <button
                  type="button"
                  className="slide-thumb-move"
                  title="Șterge slide-ul"
                  onClick={(e) => {
                    e.stopPropagation();
                    removeSlide(i);
                  }}
                >
                  ×
                </button>
              </div>
            </div>
          ))}

          <button type="button" className="slide-thumb slide-thumb-add" onClick={addSlide}>
            + Slide
          </button>

          <button
            type="button"
            className={`slide-thumb slide-thumb-closing ${selected === closingIndex ? "active" : ""}`}
            style={{ background: `linear-gradient(135deg, ${shadeHex(t.primary, 0.5)}, ${t.primary})` }}
            onClick={() => setSelected(closingIndex)}
          >
            Final
          </button>
        </div>

        <div className="slide-canvas-main">
          {selected === 0 && (
            <div
              className="slide-canvas slide-canvas-cover"
              style={{ background: `linear-gradient(135deg, ${t.primary}, ${shadeHex(t.primary, 0.5)})` }}
            >
              {t.motif !== "general" && (
                <div
                  className="slide-cover-chip"
                  style={{ background: t.accent, color: shadeHex(t.accent, 0.55) }}
                >
                  {t.label.toUpperCase()}
                </div>
              )}
              <textarea
                className="slide-cover-title"
                value={title}
                placeholder="Titlul prezentării"
                onChange={(e) => setTitle(e.target.value)}
              />
              <div className="slide-cover-rule" style={{ background: t.accent }} />
              <textarea
                className="slide-cover-subtitle"
                style={{ color: tintHex(t.accent, 0.3) }}
                value={subtitle}
                placeholder="Subtitlu"
                onChange={(e) => setSubtitle(e.target.value)}
              />
            </div>
          )}

          {selected > 0 && selected <= slides.length && (
            <div className="slide-canvas slide-canvas-content">
              <div
                className="slide-content-header"
                style={{ background: `linear-gradient(to right, ${t.primary}, ${shadeHex(t.primary, 0.3)})` }}
              >
                <textarea
                  value={slides[selected - 1].heading}
                  placeholder="Titlu slide"
                  onChange={(e) => updateSlide(selected - 1, { heading: e.target.value })}
                />
              </div>
              <div className="slide-content-strip" style={{ background: t.accent }} />
              <div className="slide-content-body">
                <div className="slide-content-rail" style={{ background: t.accent }} />
                <div className="slide-content-bullets">
                  {slides[selected - 1].bullets.map((bullet, bi) => (
                    <div className="slide-bullet-row" key={bi}>
                      <span className="slide-bullet-dot" style={{ background: t.accent }} />
                      <textarea
                        value={bullet}
                        style={{ color: t.dark }}
                        onChange={(e) => updateBullet(selected - 1, bi, e.target.value)}
                      />
                      <button
                        type="button"
                        className="slide-bullet-remove"
                        onClick={() => removeBullet(selected - 1, bi)}
                      >
                        ×
                      </button>
                    </div>
                  ))}
                  <button
                    type="button"
                    className="button-secondary button-small"
                    onClick={() => addBullet(selected - 1)}
                  >
                    + Idee
                  </button>
                </div>
                {slideImages[selected - 1] && (
                  <div className="slide-content-diagram">
                    <img src={slideImages[selected - 1]!} alt="Diagramă" />
                  </div>
                )}
              </div>
            </div>
          )}

          {selected === closingIndex && (
            <div
              className="slide-canvas slide-canvas-closing"
              style={{ background: `linear-gradient(135deg, ${shadeHex(t.primary, 0.5)}, ${t.primary})` }}
            >
              <div className="slide-closing-badge" style={{ background: t.primary, borderColor: t.accent }} />
              <div className="slide-closing-title">Mulțumim!</div>
              <div className="slide-closing-subtitle" style={{ color: tintHex(t.accent, 0.2) }}>
                {subtitle}
              </div>
            </div>
          )}
        </div>
      </div>

      {selected > 0 && selected <= slides.length && (
        <div className="field">
          <label>Notițe pentru profesor (nu apar pe slide)</label>
          <textarea
            rows={2}
            value={slides[selected - 1].notes || ""}
            onChange={(e) => updateSlide(selected - 1, { notes: e.target.value })}
          />
        </div>
      )}

      <div className="button-row">
        <button onClick={handleSave} disabled={saving || !path}>
          {saving ? "Se regenerează..." : "Regenerează .pptx"}
        </button>
      </div>
      <ExportActions artifact={{ path, displayPath: display, kind: "presentation" }} status={status} />
    </div>
  );
}
