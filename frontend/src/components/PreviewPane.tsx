import { ContentType, GenerateResult } from "../api";
import AnimationEditor from "./editors/AnimationEditor";
import PresentationEditor from "./editors/PresentationEditor";
import QuizEditor from "./editors/QuizEditor";
import TextEditor from "./editors/TextEditor";

export type Phase = "idle" | "connecting" | "generating" | "processing" | "done" | "error" | "aborted";

interface Props {
  phase: Phase;
  streamingText: string;
  thinkingText: string;
  result: GenerateResult | null;
  resultContentType: ContentType | null;
  error: string | null;
  saveWarning: string | null;
  savedPath: string | null;
  displayPath: string | null;
  onStop: () => void;
}

const PHASE_LABELS: Record<string, string> = {
  connecting: "🔌 Se conectează la NVIDIA...",
  generating: "✍️ Modelul generează conținutul...",
  processing: "⚙️ Se procesează răspunsul...",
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
            ⏹ Oprește
          </button>
        </div>
        {streamingText && <pre className="streaming-text">{streamingText}</pre>}
        {!streamingText && thinkingText && (
          <div>
            <p className="hint">💭 Modelul gândește (nu e răspunsul final):</p>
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
        <p className="hint-error">⏹ Generarea a fost oprită.</p>
      </div>
    );
  }

  if (phase === "error") {
    return (
      <div className="preview preview-empty">
        <p className="hint-error">⚠️ {error}</p>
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
      {saveWarning && <p className="hint-error">⚠️ {saveWarning}</p>}

      {result.kind === "text" && (
        <TextEditor
          text={result.text}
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
        <PresentationEditor outline={result.outline} savedPath={savedPath} displayPath={displayPath} />
      )}
    </div>
  );
}
