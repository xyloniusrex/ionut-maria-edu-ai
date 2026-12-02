// A harness error (code + what/why/how) or a plain client-side validation
// message (code/why/how absent) — both render through the same block.
export interface DisplayError {
  code?: string;
  what: string;
  why?: string;
  how?: string;
  detail?: string;
}

/** Plain labeled rows — this is the point of the error-code system: a
 * stable, greppable `code` plus what/why/how as separate fields, not one
 * colored sentence. Shared by PreviewPane (generation errors) and
 * ExportActions (plugin failures). */
export default function ErrorBlock({ error, label }: { error: DisplayError; label: string }) {
  return (
    <div className="error-block">
      <div className="error-block-title">
        {label}
        {error.code && <code className="error-code">{error.code}</code>}
      </div>
      <dl>
        <dt>Ce s-a întâmplat</dt>
        <dd>{error.what}</dd>
        {error.why && (
          <>
            <dt>De ce</dt>
            <dd>{error.why}</dd>
          </>
        )}
        {error.how && (
          <>
            <dt>Cum se repară</dt>
            <dd>{error.how}</dd>
          </>
        )}
        {error.detail && (
          <>
            <dt>Detaliu</dt>
            <dd className="error-detail">{error.detail}</dd>
          </>
        )}
      </dl>
    </div>
  );
}
