import { useRef, useState } from "react";

import { ContentType, GenerateResult, quizPlayerUrl, streamGenerate } from "./api";
import ModelPicker from "./components/ModelPicker";
import PreviewPane, { Phase } from "./components/PreviewPane";
import SettingsPanel from "./components/SettingsPanel";
import TerminalPanel from "./components/TerminalPanel";

const GRADES = [
  { value: 0, label: "Pregătitoare" },
  { value: 1, label: "Clasa I" },
  { value: 2, label: "Clasa a II-a" },
  { value: 3, label: "Clasa a III-a" },
  { value: 4, label: "Clasa a IV-a" },
];

const CONTENT_TYPES: { value: ContentType; label: string; emoji: string }[] = [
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
  const [contentType, setContentType] = useState<ContentType>("lectie");

  const [phase, setPhase] = useState<Phase>("idle");
  const [streamingText, setStreamingText] = useState("");
  const [thinkingText, setThinkingText] = useState("");
  const [result, setResult] = useState<GenerateResult | null>(null);
  const [resultContentType, setResultContentType] = useState<ContentType | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveWarning, setSaveWarning] = useState<string | null>(null);
  const [savedPath, setSavedPath] = useState<string | null>(null);
  const [displayPath, setDisplayPath] = useState<string | null>(null);

  const [showTerminal, setShowTerminal] = useState(false);
  const [showSettings, setShowSettings] = useState(false);

  const abortRef = useRef<AbortController | null>(null);

  const effectiveModel = customModel.trim() || model;
  const loading = phase === "connecting" || phase === "generating" || phase === "processing";

  function handleStop() {
    abortRef.current?.abort();
  }

  async function handleGenerate() {
    if (!topic.trim()) {
      setError("Scrie mai întâi un subiect, de exemplu „Adunarea până la 10”.");
      setPhase("error");
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    const requestedType = contentType;
    setPhase("connecting");
    setStreamingText("");
    setThinkingText("");
    setResult(null);
    setError(null);
    setSaveWarning(null);
    setSavedPath(null);
    setDisplayPath(null);

    const req = { model: effectiveModel, grade, subject, topic, content_type: requestedType };

    try {
      await streamGenerate(
        req,
        (event) => {
          if (event.phase === "connecting") {
            setPhase("connecting");
          } else if (event.phase === "generating") {
            setPhase("generating");
          } else if (event.phase === "thinking") {
            setPhase("generating");
            setThinkingText((t) => t + event.text);
          } else if (event.phase === "delta") {
            setPhase("generating");
            setStreamingText((t) => t + event.text);
          } else if (event.phase === "processing") {
            setPhase("processing");
          } else if (event.phase === "save_error") {
            setSaveWarning(event.detail);
          } else if (event.phase === "done") {
            setResult(event.result);
            setResultContentType(requestedType);
            setSavedPath(event.saved_path);
            setDisplayPath(event.display_path);
            setPhase("done");
            if (requestedType === "quiz" && event.saved_path) {
              // Best-effort auto-launch: by the time a multi-second stream
              // finishes, the browser's "user activation" window from the
              // original click has usually expired, so most browsers will
              // silently block this — the explicit launch link in
              // QuizEditor is the reliable path either way.
              window.open(quizPlayerUrl(event.saved_path), "_blank");
            }
          } else if (event.phase === "error") {
            setError(event.detail);
            setPhase("error");
          }
        },
        controller.signal
      );
    } catch (err: any) {
      if (err.name === "AbortError") {
        setPhase("aborted");
      } else {
        setError(err.message || "Ceva nu a mers bine.");
        setPhase("error");
      }
    } finally {
      abortRef.current = null;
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
          <PreviewPane
            phase={phase}
            streamingText={streamingText}
            thinkingText={thinkingText}
            result={result}
            resultContentType={resultContentType}
            error={error}
            saveWarning={saveWarning}
            savedPath={savedPath}
            displayPath={displayPath}
            onStop={handleStop}
          />
        </main>
      </div>

      <TerminalPanel open={showTerminal} />
      <SettingsPanel open={showSettings} onClose={() => setShowSettings(false)} />
    </div>
  );
}
