import { ContentType, GenerateResult, PluginRunResult } from "../api";
import AnimationEditor from "./editors/AnimationEditor";
import ErrorBlock, { DisplayError } from "./ErrorBlock";
import PresentationEditor from "./editors/PresentationEditor";
import QuizEditor from "./editors/QuizEditor";
import TextEditor from "./editors/TextEditor";

export type { DisplayError };
export type Phase = "idle" | "connecting" | "generating" | "processing" | "done" | "error" | "aborted";

interface Props {
  phase: Phase;
  streamingText: string;
  thinkingText: string;
  result: GenerateResult | null;
  resultContentType: ContentType | null;
  error: DisplayError | null;
  saveWarning: DisplayError | null;
  savedPath: string | null;
  displayPath: string | null;
  pluginResults: (PluginRunResult & { plugin_id: string })[];
  onStop: () => void;
}

const PHASE_LABELS: Record<string, string> = {
  connecting: "Se conectează la NVIDIA...",
  generating: "Modelul generează conținutul...",
  processing: "Se procesează răspunsul...",
};

export default function PreviewPane({
  phase,
  streamingText,
  thinkingText,
  result,
  resultContentType,
  error,
  saveWarning,
  savedPath,
  displayPath,
  pluginResults,
  onStop,
}: Props) {
  const isActive = phase === "connecting" || phase === "generating" || phase === "processing";

  if (isActive) {
    return (
      <div className="preview preview-active">
        <div className="activity-bar">
          <div className="spinner spinner-small" />
          <span>{PHASE_LABELS[phase]}</span>
          <button className="stop-btn" onClick={onStop}>
            Oprește
          </button>
        </div>
        {streamingText && <pre className="streaming-text">{streamingText}</pre>}
        {!streamingText && thinkingText && (
          <div>
            <p className="hint">Modelul gândește (nu e răspunsul final):</p>
            <pre className="streaming-text streaming-thinking">{thinkingText}</pre>
          </div>
        )}
        {!streamingText && !thinkingText && (
          <p className="hint">Se așteaptă primul răspuns de la model...</p>
        )}
      </div>
    );
  }

  if (phase === "aborted") {
    return (
      <div className="preview preview-empty">
        <p className="hint-error">Generarea a fost oprită.</p>
      </div>
    );
  }

  if (phase === "error") {
    return (
      <div className="preview preview-empty">
        {error && <ErrorBlock error={error} label="Eroare" />}
      </div>
    );
  }

  if (phase !== "done" || !result) {
    return (
      <div className="preview preview-empty">
        <p>Alege opțiunile din stânga și apasă „Generează” pentru a vedea rezultatul aici.</p>
      </div>
    );
  }

  return (
    <div className="preview preview-done">
      {saveWarning && <ErrorBlock error={saveWarning} label="Avertisment la salvare" />}
      {pluginResults.map((r, i) =>
        r.ok ? (
          <p key={i} className="hint-ok">
            Trimis automat prin {r.label}
            {r.url && (
              <>
                {" — "}
                <a href={r.url} target="_blank" rel="noreferrer">
                  vezi →
                </a>
              </>
            )}
          </p>
        ) : (
          <ErrorBlock key={i} error={{ code: r.code || undefined, what: r.detail || `${r.label} a eșuat.` }} label={`${r.label} — trimitere automată eșuată`} />
        )
      )}

      {result.kind === "text" && (
        <TextEditor
          text={result.text}
          illustration={result.illustration}
          contentType={resultContentType || "lectie"}
          savedPath={savedPath}
          displayPath={displayPath}
        />
      )}
      {result.kind === "quiz" && (
        <QuizEditor quiz={result.quiz} savedPath={savedPath} displayPath={displayPath} />
      )}
      {result.kind === "animation" && (
        <AnimationEditor
          source={result.source}
          gifDataUri={result.gif_data_uri}
          savedPath={savedPath}
          displayPath={displayPath}
        />
      )}
      {result.kind === "presentation" && (
        <PresentationEditor
          outline={result.outline}
          diagrams={result.diagrams}
          theme={result.theme}
          savedPath={savedPath}
          displayPath={displayPath}
        />
      )}
    </div>
  );
}
