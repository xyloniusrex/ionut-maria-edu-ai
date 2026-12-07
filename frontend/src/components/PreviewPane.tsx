import { AgentEvent, ContentType, GenerateResult, PluginRunResult, RefineContext } from "../api";
import { AgentBoard, AgentSummary } from "./AgentActivity";
import AnimationEditor from "./editors/AnimationEditor";
import ErrorBlock, { DisplayError } from "./ErrorBlock";
import PresentationEditor from "./editors/PresentationEditor";
import QuizEditor from "./editors/QuizEditor";
import TextEditor from "./editors/TextEditor";

export type { DisplayError };
export type Phase = "idle" | "connecting" | "generating" | "processing" | "done" | "error" | "aborted";

interface Props {
  phase: Phase;
  processingSeconds: number;
  retry: { attempt: number; of: number; fallback?: boolean } | null;
  streamingText: string;
  thinkingText: string;
  // Whether this generation runs the multi-agent pipeline — which is what
  // makes the streamed text a *plan* rather than the finished material.
  pipeline: { enabled: boolean; model: string } | null;
  agentEvents: AgentEvent[];
  result: GenerateResult | null;
  resultContentType: ContentType | null;
  // Handed to whichever editor mounts, so its follow-up field knows what
  // material it is asking about. Null until something has been generated.
  refineContext: RefineContext | null;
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
  processing: "Se procesează răspunsul (diagrame, desene, fișier)...",
};

// With the pipeline on, the two visible phases mean something different:
// the streamed text is the architect's plan, and "processing" is where the
// per-slide / per-section / per-question agents actually work.
const PIPELINE_PHASE_LABELS: Record<string, string> = {
  connecting: "Se conectează la NVIDIA...",
  generating: "Arhitectul planifică materialul...",
  processing: "Agenții scriu, verifică și ilustrează...",
};

export default function PreviewPane({
  phase,
  processingSeconds,
  retry,
  streamingText,
  thinkingText,
  pipeline,
  agentEvents,
  result,
  resultContentType,
  refineContext,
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
          <span>
            {(pipeline?.enabled ? PIPELINE_PHASE_LABELS : PHASE_LABELS)[phase]}
            {/* The post-processing step (diagram subagent + sandboxed
                renders) can legitimately run for a minute or more. The
                counter is the difference between "it's working" and
                "it's frozen". */}
            {phase === "processing" && processingSeconds >= 3 && (
              <span className="activity-elapsed"> {Math.round(processingSeconds)}s</span>
            )}
          </span>
          <button className="stop-btn" onClick={onStop}>
            Oprește
          </button>
        </div>
        {streamingText && (
          <>
            {pipeline?.enabled && (
              <p className="hint">
                Planul materialului (nu textul final — acesta e scris apoi de câte un agent per
                slide/secțiune):
              </p>
            )}
            <pre className="streaming-text">{streamingText}</pre>
          </>
        )}
        <AgentBoard events={agentEvents} />
        {!streamingText && thinkingText && (
          <div>
            <p className="hint">Modelul gândește (nu e răspunsul final):</p>
            <pre className="streaming-text streaming-thinking">{thinkingText}</pre>
          </div>
        )}
        {retry && (
          <p className="hint-error">
            Modelul nu a scris nimic la prima încercare (a consumat tot bugetul „gândind”). Se încearcă
            din nou — încercarea {retry.attempt} din {retry.of}
            {retry.fallback && ", cu modelul de rezervă"}.
          </p>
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

      <AgentSummary report={result.agents} />

      {result.kind === "text" && (
        <TextEditor
          text={result.text}
          illustration={result.illustration}
          contentType={resultContentType || "lectie"}
          refineContext={refineContext}
          savedPath={savedPath}
          displayPath={displayPath}
        />
      )}
      {result.kind === "quiz" && (
        <QuizEditor
          quiz={result.quiz}
          refineContext={refineContext}
          savedPath={savedPath}
          displayPath={displayPath}
        />
      )}
      {result.kind === "animation" && (
        <AnimationEditor
          source={result.source}
          gifDataUri={result.gif_data_uri}
          refineContext={refineContext}
          savedPath={savedPath}
          displayPath={displayPath}
        />
      )}
      {result.kind === "presentation" && (
        <PresentationEditor
          outline={result.outline}
          diagrams={result.diagrams}
          theme={result.theme}
          layout={result.layout}
          fit={result.fit}
          refineContext={refineContext}
          savedPath={savedPath}
          displayPath={displayPath}
        />
      )}
    </div>
  );
}
