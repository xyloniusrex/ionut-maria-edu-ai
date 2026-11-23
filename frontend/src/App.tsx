import { useState } from "react";

import {
  generateAnimation,
  generatePresentation,
  generateQuiz,
  generateText,
} from "./api";
import ModelPicker from "./components/ModelPicker";
import PreviewPane, { PreviewResult } from "./components/PreviewPane";
import SettingsPanel from "./components/SettingsPanel";
import TerminalPanel from "./components/TerminalPanel";

const GRADES = [
  { value: 0, label: "Pregătitoare" },
  { value: 1, label: "Clasa I" },
  { value: 2, label: "Clasa a II-a" },
  { value: 3, label: "Clasa a III-a" },
  { value: 4, label: "Clasa a IV-a" },
];

const CONTENT_TYPES: { value: string; label: string; emoji: string }[] = [
  { value: "lectie", label: "Lecție", emoji: "📘" },
  { value: "poveste", label: "Poveste", emoji: "📖" },
  { value: "quiz", label: "Quiz", emoji: "❓" },
  { value: "prezentare", label: "Prezentare PPT", emoji: "📊" },
  { value: "animatie", label: "Animație", emoji: "🎬" },
];

const SUBJECTS = [
  "Matematică",
  "Limba română",
  "Științe ale naturii",
  "Istorie",
  "Geografie",
  "Educație civică",
  "Muzică și mișcare",
];

export default function App() {
  const [model, setModel] = useState("");
  const [customModel, setCustomModel] = useState("");
  const [grade, setGrade] = useState(1);
  const [subject, setSubject] = useState(SUBJECTS[0]);
  const [topic, setTopic] = useState("");
  const [contentType, setContentType] = useState("lectie");

  const [result, setResult] = useState<PreviewResult>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showTerminal, setShowTerminal] = useState(false);
  const [showSettings, setShowSettings] = useState(false);

  const effectiveModel = customModel.trim() || model;

  async function handleGenerate() {
    if (!topic.trim()) {
      setError("Scrie mai întâi un subiect, de exemplu „Adunarea până la 10”.");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);

    const req = { model: effectiveModel, grade, subject, topic, content_type: contentType as any };

    try {
      if (contentType === "lectie" || contentType === "poveste") {
        const res = await generateText(req);
        setResult({ kind: "text", text: res.text });
      } else if (contentType === "quiz") {
        const res = await generateQuiz(req);
        setResult({ kind: "quiz", quiz: res.quiz });
      } else if (contentType === "animatie") {
        const res = await generateAnimation(req);
        setResult({ kind: "animation", html: res.html });
      } else if (contentType === "prezentare") {
        const { blob, filename } = await generatePresentation(req);
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        setResult({ kind: "presentation", filename });
      }
    } catch (err: any) {
      setError(err.message || "Ceva nu a mers bine.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <h1>🌈 Asistent Educațional AI</h1>
        <p>Lecții, povești, quiz-uri, prezentări și animații pentru clasele 0-IV, create cu modele NVIDIA.</p>
        <div className="header-actions">
          <button className="header-btn" onClick={() => setShowSettings(true)}>
            ⚙️ Setări
          </button>
          <button className="header-btn" onClick={() => setShowTerminal((v) => !v)}>
            {showTerminal ? "Ascunde terminalul" : "🖥️ Terminal debug"}
          </button>
        </div>
      </header>

      <div className="app-body">
        <aside className="sidebar">
          <ModelPicker value={model} onChange={setModel} />

          <div className="field">
            <label>Sau introdu alt ID de model NVIDIA (avansat)</label>
            <input
              type="text"
              placeholder="ex: deepseek-ai/deepseek-v4-flash"
              value={customModel}
              onChange={(e) => setCustomModel(e.target.value)}
            />
            {customModel.trim() && (
              <p className="hint">Se va folosi acest model în locul celui selectat mai sus.</p>
            )}
          </div>

          <div className="field">
            <label>Clasă</label>
            <div className="pill-group">
              {GRADES.map((g) => (
                <button
                  key={g.value}
                  className={"pill" + (grade === g.value ? " pill-active" : "")}
                  onClick={() => setGrade(g.value)}
                >
                  {g.label}
                </button>
              ))}
            </div>
          </div>

          <div className="field">
            <label>Materie</label>
            <select value={subject} onChange={(e) => setSubject(e.target.value)}>
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Tip de conținut</label>
            <div className="pill-group">
              {CONTENT_TYPES.map((c) => (
                <button
                  key={c.value}
                  className={"pill" + (contentType === c.value ? " pill-active" : "")}
                  onClick={() => setContentType(c.value)}
                >
                  {c.emoji} {c.label}
                </button>
              ))}
            </div>
          </div>

          <div className="field">
            <label>Subiect</label>
            <textarea
              placeholder="Ex: Adunarea până la 10, Ciclul apei, Animalele din pădure..."
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              rows={3}
            />
          </div>

          <button className="generate-btn" onClick={handleGenerate} disabled={loading}>
            {loading ? "Se generează..." : "✨ Generează"}
          </button>
        </aside>

        <main className="main">
          <PreviewPane result={result} loading={loading} error={error} />
        </main>
      </div>

      <TerminalPanel open={showTerminal} />
      <SettingsPanel open={showSettings} onClose={() => setShowSettings(false)} />
    </div>
  );
}
