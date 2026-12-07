import { useEffect, useState } from "react";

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

/** Seconds since the generation became active, ticking once a second.
 *
 * Matters more than it looks: nothing times a generation out any more, so
 * the only thing deciding when to stop waiting is the person watching —
 * and they need to know whether it has been forty seconds or four
 * minutes. The backend's own counter only covers post-processing; this one
 * covers the whole wait, including the stretch where a reasoning model is
 * thinking and nothing else is on screen. */
function useElapsed(active: boolean): number {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (!active) {
      setSeconds(0);
      return;
    }
    const started = Date.now();
    const timer = window.setInterval(() => setSeconds(Math.round((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return seconds;
}

function formatElapsed(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  return `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, "0")}s`;
}

export default function PreviewPane({
  phase,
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
  const elapsed = useElapsed(isActive);

  if (isActive) {
    return (
      <div className="preview preview-active">
        <div className="activity-bar">
          <div className="spinner spinner-small" />
          <span>
            {(pipeline?.enabled ? PIPELINE_PHASE_LABELS : PHASE_LABELS)[phase]}
            {/* A generation legitimately runs for minutes, and nothing
                stops it on a clock any more. The counter is what makes
                the wait a decision instead of a guess. */}
            <span className="activity-elapsed"> {formatElapsed(elapsed)}</span>
          </span>
          <button className="stop-btn" onClick={onStop}>
            ⏹ Oprește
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
          <p className="hint">
            Se așteaptă primul răspuns de la model... Unele modele „gândesc” un minut sau două
            înainte să scrie prima literă.
          </p>
        )}
        {/* Said out loud once the wait stops looking normal: there is no
            timeout, so a generation that is genuinely stuck will sit here
            until it is stopped by hand. */}
        {elapsed >= 150 && (
          <p className="hint">
            Durează de {formatElapsed(elapsed)}. Nu există niciun timeout — generarea așteaptă cât e
            nevoie, iar dacă pare blocată, singurul lucru care o oprește e butonul „⏹ Oprește”.
          </p>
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
