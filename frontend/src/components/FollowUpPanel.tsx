import { useRef, useState } from "react";

import {
  ArtifactEnvelope,
  HarnessApiError,
  RefineContext,
  RefinedArtifact,
  streamRefine,
} from "../api";
import ErrorBlock, { DisplayError } from "./ErrorBlock";

/** "Now change this" — the follow-up on material that already exists.
 *
 * The gap this fills: before it, a deck that came out 80% right had two
 * ways forward, and both were bad. Re-generate from the same topic and
 * lose the 80% that was fine, or fix every slide by hand. What was
 * missing was the thing a teacher would actually say out loud — "slide 3
 * is too hard for them" — so that is what this takes.
 *
 * Three deliberate choices:
 *
 *  - nothing is saved. The agent returns a revised artifact, the editor
 *    applies it to its own state, and the file on disk only changes when
 *    the teacher presses the editor's save button. A follow-up that got
 *    it wrong costs a re-read, not a damaged file.
 *  - the instructions stack. Each one is replayed to the agent with the
 *    next (see services/refine.HISTORY_LIMIT), so "make it shorter" then
 *    "now add a slide" doesn't undo the first request.
 *  - it says what it changed. The agent returns a short list, shown under
 *    each turn — the only part of a revision a teacher can check faster
 *    than re-reading the material itself.
 */

interface Turn {
  instruction: string;
  summary: string[];
  model: string;
}

interface Props {
  /** Captured when the generation finished — see `RefineContext`. Null
   * while no material has been generated, which is when this renders
   * nothing at all. */
  context: RefineContext | null;
  /** Read lazily, at send time, so the agent sees the teacher's own edits
   * and not the state the editor mounted with. */
  artifact: () => ArtifactEnvelope;
  onApply: (artifact: RefinedArtifact) => void;
  /** Shown as the field's placeholder — each editor phrases its own
   * examples, because "scoate ultima întrebare" only makes sense for a
   * quiz. */
  placeholder: string;
}

export default function FollowUpPanel({ context, artifact, onApply, placeholder }: Props) {
  const [instruction, setInstruction] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [thinking, setThinking] = useState("");
  const [error, setError] = useState<DisplayError | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  if (!context) return null;

  function handleStop() {
    abortRef.current?.abort();
  }

  async function handleSend() {
    const asked = instruction.trim();
    // Re-checked inside the handler, not just at render: a narrowing on
    // a prop doesn't survive into a closure.
    if (!asked || busy || !context) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setBusy(true);
    setError(null);
    setThinking("");

    try {
      await streamRefine(
        {
          ...context,
          instruction: asked,
          artifact: artifact(),
          history: turns.map((turn) => turn.instruction),
        },
        (event) => {
          if (event.phase === "thinking" || event.phase === "delta") {
            // The whole answer is one artifact, so there is nothing
            // readable to show as it arrives — but the fact that tokens
            // *are* arriving is worth showing, and a reasoning model can
            // think for a while before the first one.
            setThinking((t) => (t + event.text).slice(-400));
          } else if (event.phase === "done") {
            onApply(event.artifact);
            setTurns((list) => [
              ...list,
              { instruction: asked, summary: event.summary, model: event.model },
            ]);
            setInstruction("");
          } else if (event.phase === "error") {
            setError({
              code: event.code,
              what: event.what,
              why: event.why,
              how: event.how,
              detail: event.detail,
            });
          }
        },
        controller.signal
      );
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        setError(
          err instanceof HarnessApiError
            ? err.info
            : { what: err?.message || "Modificarea nu a putut fi trimisă." }
        );
      }
    } finally {
      setBusy(false);
      setThinking("");
      abortRef.current = null;
    }
  }

  return (
    <div className="followup">
      <div className="followup-head">
        <h4>Cere o modificare</h4>
        <span className="hint">
          Scrie în română ce vrei schimbat. Materialul de pe ecran se actualizează; fișierul se
          rescrie abia când salvezi.
        </span>
      </div>

      {turns.length > 0 && (
        <ol className="followup-log">
          {turns.map((turn, i) => (
            <li key={i}>
              <p className="followup-asked">„{turn.instruction}”</p>
              {turn.summary.length > 0 ? (
                <ul className="hint followup-changes">
                  {turn.summary.map((line, j) => (
                    <li key={j}>{line}</li>
                  ))}
                </ul>
              ) : (
                <p className="hint">Aplicat. (Agentul nu a detaliat ce a schimbat.)</p>
              )}
            </li>
          ))}
        </ol>
      )}

      {error && <ErrorBlock error={error} label="Modificarea nu a reușit" />}

      <textarea
        rows={2}
        className="followup-input"
        placeholder={placeholder}
        value={instruction}
        disabled={busy}
        onChange={(e) => setInstruction(e.target.value)}
        onKeyDown={(e) => {
          // Enter sends, Shift+Enter breaks the line: these are one-line
          // instructions, and reaching for a button after every one of
          // them is what makes an iterative tool feel slow.
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            handleSend();
          }
        }}
      />

      <div className="button-row followup-actions">
        <button onClick={handleSend} disabled={busy || !instruction.trim()}>
          {busy ? "Se modifică..." : "Trimite modificarea"}
        </button>
        {busy && (
          <button className="button-secondary" onClick={handleStop}>
            Oprește
          </button>
        )}
        {busy && (
          <span className="hint followup-thinking">
            {thinking ? "Agentul scrie..." : "Agentul citește materialul..."}
          </span>
        )}
      </div>
    </div>
  );
}
