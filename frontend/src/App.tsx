import { useEffect, useMemo, useRef, useState } from "react";

import {
  AgentEvent,
  ContentType,
  fetchSkills,
  fetchStyleOptions,
  fetchSubjects,
  GenerateResult,
  HarnessApiError,
  HarnessErrorInfo,
  PluginRunResult,
  quizPlayerUrl,
  RefineContext,
  SkillInfo,
  streamGenerate,
  StyleGroup,
  SubjectsManifest,
} from "./api";
import ModelPicker from "./components/ModelPicker";
import PreviewPane, { DisplayError, Phase } from "./components/PreviewPane";
import SettingsPanel from "./components/SettingsPanel";
import TerminalPanel from "./components/TerminalPanel";

const GRADES = [
  { value: 0, label: "Pregătitoare" },
  { value: 1, label: "Clasa I" },
  { value: 2, label: "Clasa a II-a" },
  { value: 3, label: "Clasa a III-a" },
  { value: 4, label: "Clasa a IV-a" },
];

// The "no profile claimed this" subject: selecting it reveals a free-text
// field, and whatever is typed there becomes the subject's name in the
// prompts (see backend/app/services/subjects.resolve).
const FREE_SUBJECT_ID = "general";

// The exact slide counts the sidebar offers, plus "Automat" (0), which
// leaves the house style's range in force. Capped at 15 because past
// that a single generation is both slow and not a lesson any more — the
// range in Setări → Prezentări still goes to 30 for anyone who means it.
const SLIDE_COUNTS = [0, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15];

function errorFromCatch(err: any): DisplayError {
  if (err instanceof HarnessApiError) return err.info;
  return { what: err?.message || "Ceva nu a mers bine." };
}

function errorFromEvent(event: { code: string } & HarnessErrorInfo): DisplayError {
  return { code: event.code, what: event.what, why: event.why, how: event.how, detail: event.detail };
}

export default function App() {
  const [skills, setSkills] = useState<SkillInfo[]>([]);
  const [model, setModel] = useState("");
  const [customModel, setCustomModel] = useState("");
  const [grade, setGrade] = useState(1);
  // Subject profiles come from the server (backend/app/services/subjects.py)
  // so the picker, the prompts and the per-subject fine tuning all read one
  // list — and so a subject can be hidden or renamed from Settings.
  const [subjectsManifest, setSubjectsManifest] = useState<SubjectsManifest | null>(null);
  const [subjectId, setSubjectId] = useState("");
  const [freeSubject, setFreeSubject] = useState("");
  const [topic, setTopic] = useState("");
  const [contentType, setContentType] = useState<ContentType>("");
  // The pre-generation writing pickers and the current selection, keyed by
  // group ("tone" | "length" | "detail"). Both come from the server so the
  // labels and the prompt text behind them can't drift apart.
  const [styleGroups, setStyleGroups] = useState<StyleGroup[]>([]);
  const [styleValues, setStyleValues] = useState<Record<string, string>>({});
  // An exact number of slides for this generation; 0 = the house style's
  // range. Only sent for presentation skills — nothing else has slides.
  const [slideCount, setSlideCount] = useState(0);

  const [phase, setPhase] = useState<Phase>("idle");
  // Seconds the backend has been post-processing (running the slide/section
  // agents, building diagrams, assembling the .pptx). Shown so a long
  // but healthy wait doesn't look like a hang.
  const [processingSeconds, setProcessingSeconds] = useState(0);
  // Set when the model answered nothing at all and the backend is
  // retrying — worth saying out loud, since the wait doubles.
  const [retry, setRetry] = useState<{ attempt: number; of: number; fallback?: boolean } | null>(
    null
  );
  const [streamingText, setStreamingText] = useState("");
  const [thinkingText, setThinkingText] = useState("");
  // Whether this generation is running the multi-agent pipeline, which is
  // what makes the streamed text a *plan* rather than the material.
  const [pipeline, setPipeline] = useState<{ enabled: boolean; model: string } | null>(null);
  // Every agent step, in arrival order. Grouped for display by PreviewPane.
  const [agentEvents, setAgentEvents] = useState<AgentEvent[]>([]);
  const [result, setResult] = useState<GenerateResult | null>(null);
  const [resultContentType, setResultContentType] = useState<ContentType | null>(null);
  // What the follow-up agent is told about the material now on screen.
  // Frozen at the moment the generation finished rather than read from
  // the sidebar when a follow-up is sent: by then the teacher may have
  // typed the next topic, and "fă-l mai simplu" is about this deck.
  const [resultContext, setResultContext] = useState<RefineContext | null>(null);
  const [error, setError] = useState<DisplayError | null>(null);
  const [saveWarning, setSaveWarning] = useState<DisplayError | null>(null);
  const [savedPath, setSavedPath] = useState<string | null>(null);
  const [displayPath, setDisplayPath] = useState<string | null>(null);
  const [pluginResults, setPluginResults] = useState<(PluginRunResult & { plugin_id: string })[]>([]);

  const [showTerminal, setShowTerminal] = useState(false);
  const [showSettings, setShowSettings] = useState(false);

  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    fetchStyleOptions()
      .then((options) => {
        setStyleGroups(options.groups);
        setStyleValues(options.defaults);
      })
      // No pickers rendered on failure; the backend then applies the saved
      // defaults for a request that carries none, so generation still works.
      .catch(() => setStyleGroups([]));
  }, []);

  useEffect(() => {
    fetchSkills()
      .then((list) => {
        setSkills(list);
        if (list.length > 0) setContentType((ct) => ct || list[0].id);
      })
      .catch(() => setSkills([]));
  }, []);

  useEffect(() => {
    fetchSubjects()
      .then(setSubjectsManifest)
      .catch(() => setSubjectsManifest(null));
  }, [showSettings]);

  // A subject exists only for the grades it is taught in (Istorie starts in
  // clasa a III-a), and can be switched off entirely in Settings.
  const availableSubjects = useMemo(() => {
    if (!subjectsManifest) return [];
    return subjectsManifest.subjects.filter(
      (subject) =>
        subject.grades.includes(grade) && subjectsManifest.overrides[subject.id]?.enabled !== false
    );
  }, [subjectsManifest, grade]);

  useEffect(() => {
    if (availableSubjects.length === 0) return;
    if (!availableSubjects.some((subject) => subject.id === subjectId)) {
      setSubjectId(availableSubjects[0].id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [availableSubjects]);

  const selectedSubject = availableSubjects.find((subject) => subject.id === subjectId);
  const subjectLabel =
    subjectId === FREE_SUBJECT_ID && freeSubject.trim()
      ? freeSubject.trim()
      : subjectsManifest?.overrides[subjectId]?.label || selectedSubject?.label || "";

  const selectedSkill = skills.find((skill) => skill.id === contentType);
  const effectiveModel = customModel.trim() || model;
  const loading = phase === "connecting" || phase === "generating" || phase === "processing";

  function handleStop() {
    abortRef.current?.abort();
  }

  async function handleGenerate() {
    if (!topic.trim()) {
      setError({ what: "Scrie mai întâi un subiect, de exemplu „Adunarea până la 10”." });
      setPhase("error");
      return;
    }

    // Empty only when /api/skills failed or hasn't answered yet; without
    // this the request goes out with content_type "" and comes back as a
    // raw pydantic 422 array.
    if (!contentType) {
      setError({
        what: "Lista de tipuri de conținut nu s-a încărcat.",
        why: "Serverul backend nu a răspuns la /api/skills — probabil nu e pornit încă.",
        how: "Reîncarcă pagina. Dacă nu merge, verifică fereastra cu „docker compose up”.",
      });
      setPhase("error");
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    const requestedType = contentType;
    setPhase("connecting");
    setProcessingSeconds(0);
    setRetry(null);
    setStreamingText("");
    setThinkingText("");
    setPipeline(null);
    setAgentEvents([]);
    setResult(null);
    setError(null);
    setSaveWarning(null);
    setSavedPath(null);
    setDisplayPath(null);
    setPluginResults([]);

    const req = {
      model: effectiveModel,
      grade,
      subject: subjectLabel || "Altă materie",
      subject_id: subjectId || undefined,
      topic,
      content_type: requestedType,
      ...styleValues,
      // Omitted entirely on "Automat" and for every skill without
      // slides: the server reads its absence as "use the range".
      ...(slideCount && selectedSkill?.kind === "presentation"
        ? { slide_count: slideCount }
        : {}),
    };

    try {
      await streamGenerate(
        req,
        (event) => {
          if (event.phase === "connecting") {
            setPhase("connecting");
          } else if (event.phase === "pipeline") {
            setPipeline({ enabled: event.enabled, model: event.model });
          } else if (event.phase === "agent") {
            const { phase: _phase, ...rest } = event;
            setAgentEvents((events) => [...events, rest as AgentEvent]);
          } else if (event.phase === "generating") {
            setPhase("generating");
          } else if (event.phase === "retrying") {
            // The model produced nothing; the backend is trying again.
            // Clear what was streamed so the retry starts from blank.
            setStreamingText("");
            setThinkingText("");
            setRetry({ attempt: event.attempt, of: event.of, fallback: event.fallback });
          } else if (event.phase === "thinking") {
            setPhase("generating");
            setThinkingText((t) => t + event.text);
          } else if (event.phase === "delta") {
            setPhase("generating");
            setStreamingText((t) => t + event.text);
          } else if (event.phase === "processing") {
            setPhase("processing");
            setProcessingSeconds(event.elapsed_seconds ?? 0);
          } else if (event.phase === "save_error") {
            setSaveWarning(errorFromEvent(event));
          } else if (event.phase === "plugin_result") {
            setPluginResults((results) => [
              ...results,
              {
                plugin_id: event.plugin_id,
                label: event.label,
                ok: event.ok,
                url: event.url,
                detail: event.detail,
                code: event.code,
              },
            ]);
          } else if (event.phase === "done") {
            setResult(event.result);
            setResultContentType(requestedType);
            setResultContext({
              model: effectiveModel,
              grade,
              subject: subjectLabel || "Altă materie",
              subject_id: subjectId || undefined,
              topic,
              content_type: requestedType,
            });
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
            setError(errorFromEvent(event));
            setPhase("error");
          }
        },
        controller.signal
      );
    } catch (err: any) {
      if (err.name === "AbortError") {
        setPhase("aborted");
      } else {
        setError(errorFromCatch(err));
        setPhase("error");
      }
    } finally {
      abortRef.current = null;
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <h1>Asistent Educațional AI</h1>
        <p>Lecții, povești, quiz-uri, prezentări și animații pentru clasele 0-IV, create cu modele NVIDIA.</p>
        <div className="header-actions">
          <button className="header-btn" onClick={() => setShowSettings(true)}>
            Setări
          </button>
          <button className="header-btn" onClick={() => setShowTerminal((v) => !v)}>
            {showTerminal ? "Ascunde terminalul" : "Terminal debug"}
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
            <select value={grade} onChange={(e) => setGrade(Number(e.target.value))}>
              {GRADES.map((g) => (
                <option key={g.value} value={g.value}>
                  {g.label}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Materie</label>
            <select value={subjectId} onChange={(e) => setSubjectId(e.target.value)}>
              {availableSubjects.map((subject) => (
                <option key={subject.id} value={subject.id} title={subject.focus}>
                  {subject.emoji} {subjectsManifest?.overrides[subject.id]?.label || subject.label}
                </option>
              ))}
            </select>
            {selectedSubject && <p className="hint">{selectedSubject.focus}</p>}
            {subjectId === FREE_SUBJECT_ID && (
              <input
                type="text"
                placeholder="Numele materiei (ex: Șah, Robotică)"
                value={freeSubject}
                onChange={(e) => setFreeSubject(e.target.value)}
              />
            )}
          </div>

          <div className="field">
            <label>Tip de conținut</label>
            <select value={contentType} onChange={(e) => setContentType(e.target.value)}>
              {skills.map((s) => (
                <option key={s.id} value={s.id} title={s.description}>
                  {s.label} ({s.id})
                </option>
              ))}
            </select>
            {contentType && (
              <p className="hint">{skills.find((s) => s.id === contentType)?.description}</p>
            )}
          </div>

          {selectedSkill?.kind === "presentation" && (
            <div className="field">
              <label>Număr de slide-uri</label>
              <select value={slideCount} onChange={(e) => setSlideCount(Number(e.target.value))}>
                {SLIDE_COUNTS.map((count) => (
                  <option key={count} value={count}>
                    {count === 0 ? "Automat (după stil)" : `Exact ${count}`}
                  </option>
                ))}
              </select>
              <p className="hint">
                {slideCount === 0
                  ? "Se folosește intervalul din Setări → Prezentări (de obicei 5–7), plus ajustarea materiei."
                  : `Arhitectul primește exact ${slideCount} slide-uri de planificat, în locul intervalului din setări.`}
              </p>
            </div>
          )}

          {styleGroups.map((group) => (
            <div className="field" key={group.key}>
              <label>{group.label}</label>
              <select
                value={styleValues[group.key] || group.default}
                onChange={(e) => setStyleValues((v) => ({ ...v, [group.key]: e.target.value }))}
              >
                {group.choices.map((choice) => (
                  <option key={choice.value} value={choice.value}>
                    {choice.label}
                  </option>
                ))}
              </select>
              <p className="hint">{group.hint}</p>
            </div>
          ))}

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
            {loading ? "Se generează..." : "Generează"}
          </button>
        </aside>

        <main className="main">
          <PreviewPane
            phase={phase}
            processingSeconds={processingSeconds}
            retry={retry}
            streamingText={streamingText}
            thinkingText={thinkingText}
            pipeline={pipeline}
            agentEvents={agentEvents}
            result={result}
            resultContentType={resultContentType}
            refineContext={resultContext}
            error={error}
            saveWarning={saveWarning}
            savedPath={savedPath}
            displayPath={displayPath}
            pluginResults={pluginResults}
            onStop={handleStop}
          />
        </main>
      </div>

      <TerminalPanel
        open={showTerminal}
        subjects={subjectsManifest?.subjects || []}
        skills={skills}
        currentSubject={subjectId}
        currentGrade={grade}
      />
      <SettingsPanel open={showSettings} onClose={() => setShowSettings(false)} />
    </div>
  );
}
