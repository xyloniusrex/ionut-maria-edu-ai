import { useEffect, useState } from "react";

/** The artifact as data — the escape hatch under every editor.
 *
 * The visual editors cover what a teacher wants to do most of the time,
 * and the follow-up agent covers what is easier to say than to click. But
 * both of them can only express what they were built to express, and an
 * artifact is just JSON: there is no reason for "swap slides 2 and 5,
 * reword both headings, and move the body box on each one" to be
 * unreachable because no button for it exists.
 *
 * So the same object the editor saves and the follow-up agent reads is
 * also shown here, editable, and applied back into editor state. That is
 * what makes this thing scriptable: the JSON here is the whole contract,
 * so a teacher can paste a deck in from somewhere else, and an agent in
 * another window can be handed the text of it and asked to rewrite it.
 *
 * Collapsed by default (`<details>`): it is the floor under the editor,
 * not a thing to meet on the way in.
 */

interface Props {
  /** The current artifact. Re-serialized whenever it changes, which is
   * what keeps the panel honest after a visual edit or a follow-up. */
  value: unknown;
  /** Called with the parsed object. Throwing from here (because the JSON
   * parsed but isn't a usable artifact) shows the message in the panel,
   * so each editor validates its own shape rather than this one guessing
   * at four of them. */
  onApply: (parsed: any) => void;
  title?: string;
  hint?: string;
}

function serialize(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

export default function ArtifactSource({ value, onApply, title, hint }: Props) {
  const serialized = serialize(value);
  const [draft, setDraft] = useState(serialized);
  const [dirty, setDirty] = useState(false);
  const [status, setStatus] = useState<{ text: string; isError: boolean } | null>(null);

  // A visual edit or an applied follow-up has to show up here, but not at
  // the cost of discarding a half-typed draft — the same rule the
  // settings sections use (see settings/controls.useDraft).
  useEffect(() => {
    if (!dirty) setDraft(serialized);
  }, [serialized, dirty]);

  function handleApply() {
    let parsed: unknown;
    try {
      parsed = JSON.parse(draft);
    } catch (err: any) {
      setStatus({ text: `JSON invalid: ${err?.message || err}`, isError: true });
      return;
    }
    try {
      onApply(parsed);
      setDirty(false);
      setStatus({ text: "Aplicat în editor. Salvează ca să rescrii fișierul.", isError: false });
    } catch (err: any) {
      setStatus({ text: err?.message || "Structura nu este validă.", isError: true });
    }
  }

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(draft);
      setStatus({ text: "Copiat.", isError: false });
    } catch {
      // Clipboard access is denied in plenty of ordinary situations (an
      // insecure origin, a browser setting). The text is selectable in
      // the textarea either way, so this is a convenience, not a feature.
      setStatus({ text: "Browserul nu a permis copierea — selectează textul manual.", isError: true });
    }
  }

  return (
    <details className="artifact-source">
      <summary>{title || "Codul materialului (JSON) — pentru modificări directe"}</summary>
      <p className="hint">
        {hint ||
          "Exact obiectul pe care îl salvează editorul și pe care îl citește agentul de modificări. Poți să îl editezi aici, să îl copiezi în altă parte, sau să lipești altul în loc."}
      </p>
      <textarea
        className="editor-textarea editor-code"
        rows={16}
        spellCheck={false}
        value={draft}
        onChange={(e) => {
          setDraft(e.target.value);
          setDirty(true);
          setStatus(null);
        }}
      />
      <div className="button-row">
        <button onClick={handleApply} disabled={!dirty}>
          Aplică în editor
        </button>
        <button className="button-secondary" onClick={handleCopy}>
          Copiază
        </button>
        <button
          className="button-secondary"
          onClick={() => {
            setDraft(serialized);
            setDirty(false);
            setStatus(null);
          }}
          disabled={!dirty}
        >
          Renunță la modificări
        </button>
        {dirty && <span className="hint settings-dirty">neaplicat</span>}
        {status && (
          <span className={status.isError ? "hint-error" : "hint-ok"}>{status.text}</span>
        )}
      </div>
    </details>
  );
}
