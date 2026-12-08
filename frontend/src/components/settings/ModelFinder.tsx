import { useCallback, useEffect, useRef, useState } from "react";

import { fetchProbe, ModelProbe, ProbeStatus, startProbe } from "../../api";
import { Section } from "./controls";

const POLL_MS = 1500;

function ago(epochSeconds: number): string {
  const minutes = Math.round((Date.now() / 1000 - epochSeconds) / 60);
  if (minutes < 1) return "chiar acum";
  if (minutes < 60) return `acum ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `acum ${hours} h`;
  return `acum ${Math.round(hours / 24)} zile`;
}

function seconds(value: number | null | undefined): string {
  return value == null ? "—" : `${value.toFixed(1)} s`;
}

const ORDER: Record<string, number> = {
  works: 0,
  flaky: 1,
  thinks_too_long: 2,
  wrong_answer: 3,
  broken_output: 4,
  hangs: 5,
  busy: 6,
  error: 7,
  unavailable: 8,
  not_chat: 9,
};

interface Props {
  /** The saved default model ("" = automatic). */
  defaultModel: string;
  onUseAsDefault: (modelId: string) => Promise<void>;
}

/** Settings → Model și conexiune: the model finder. Shows what the last
 * probe measured on this key, runs a new one on demand, and polls while
 * one is running — including one the server started on its own (at
 * startup when results are stale, or after a new key is saved). */
export default function ModelFinder({ defaultModel, onUseAsDefault }: Props) {
  const [status, setStatus] = useState<ProbeStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  const refresh = useCallback(async () => {
    try {
      const next = await fetchProbe();
      setStatus(next);
      setError(null);
      return next;
    } catch (err: any) {
      setError(err.message);
      return null;
    }
  }, []);

  // Poll only while a probe runs; one request otherwise.
  useEffect(() => {
    let cancelled = false;
    const tick = async () => {
      const next = await refresh();
      if (!cancelled && next?.running) timer.current = window.setTimeout(tick, POLL_MS);
    };
    tick();
    return () => {
      cancelled = true;
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, [refresh, status?.running]);

  const run = async () => {
    try {
      setStatus(await startProbe());
      setError(null);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const verdicts = status?.verdicts || {};
  const recommended = status?.recommended || { default: "", fallback: "" };
  // The models in use lead the table (the recommended default, then the
  // agents' fallback); the rest follow by verdict, then speed.
  const pinned = (id: string) => (id === recommended.default ? 0 : id === recommended.fallback ? 1 : 2);
  const rows: ModelProbe[] = Object.values(status?.models || {}).sort(
    (a, b) =>
      pinned(a.id) - pinned(b.id) ||
      (ORDER[a.verdict] ?? 9) - (ORDER[b.verdict] ?? 9) ||
      (a.task_seconds ?? 1e9) - (b.task_seconds ?? 1e9)
  );
  const working = rows.filter((r) => r.verdict === "works").length;

  return (
    <Section
      title="Căutare automată de modele"
      description={
        <>
          Testează pe cheia ta fiecare model de chat din NVIDIA NIM: dacă răspunde sau rămâne blocat, și
          — de două ori — dacă scrie corect o întrebare de quiz în română (cu diacritice și răspunsul
          corect la o adunare), cât durează și dacă își consumă tot bugetul „gândind”. Dintre modelele
          din catalog care trec tot, primul devine modelul implicit (dacă nu ai ales tu unul), iar
          modelul de rezervă al agenților este cel marcat în catalog pentru asta; doar dacă acela nu
          trece, rezerva devine modelul care „gândește” cel mai puțin. Un model care a picat la căutarea
          precedentă nu e promovat, chiar dacă de data asta trece. Modelele noi, din afara
          catalogului, apar ca „găsit automat” dar nu sunt alese singure: testul arată dacă un model
          funcționează, nu cât de bine scrie pentru copii — asta rămâne decizia ta. Rulează singură
          când rezultatele lipsesc, sunt mai vechi de o săptămână sau schimbi cheia.
        </>
      }
    >
      <div className="settings-savebar">
        <button onClick={run} disabled={!!status?.running}>
          {status?.running ? "Se caută..." : "🔎 Caută modele acum"}
        </button>
        {status?.running ? (
          <span className="hint">
            {status.total
              ? `Testez ${status.done ?? 0} / ${status.total}` +
                (status.current?.length ? ` — acum: ${status.current.join(", ")}` : "")
              : "Iau lista de modele de la NVIDIA..."}
          </span>
        ) : status?.probed_at ? (
          <span className="hint">
            Ultima căutare: {ago(status.probed_at)} · {rows.length} modele testate · {working} funcționează
            {status.stale ? " · rezultate vechi" : ""}
          </span>
        ) : (
          <span className="hint">Nicio căutare încă.</span>
        )}
      </div>
      {status?.error && <p className="hint hint-error">Căutarea a eșuat: {status.error}</p>}
      {error && <p className="hint hint-error">{error}</p>}

      {rows.length > 0 && (
        <div className="finder-table-wrap">
          <table className="finder-table">
            <thead>
              <tr>
                <th>Model</th>
                <th>Rezultat</th>
                <th title="Timpul mediu pentru o întrebare de quiz">Durată</th>
                <th title="Primul token, la testul de răspuns">Primul token</th>
                <th title="Răspunde prin tool call forțat">Tools</th>
                <th>Diacritice</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const usable = row.verdict === "works" || row.verdict === "flaky";
                return (
                  <tr key={row.id} className={`finder-${row.verdict}`}>
                    <td>
                      <code>{row.id}</code>
                      <br />
                      {row.id === recommended.default && <span className="finder-badge">implicit recomandat</span>}
                      {row.id === recommended.fallback && <span className="finder-badge">rezervă agenți</span>}
                      {row.id === defaultModel && <span className="finder-badge finder-badge-own">ales de tine</span>}
                    </td>
                    <td title={row.detail || ""}>
                      <span className={`finder-verdict finder-verdict-${row.verdict}`}>
                        {verdicts[row.verdict] || row.verdict}
                      </span>
                      {row.detail && <div className="hint finder-detail">{row.detail}</div>}
                    </td>
                    <td>{seconds(row.task_seconds)}</td>
                    <td>{seconds(row.first_token_seconds)}</td>
                    <td>{row.responsive === false || row.runs === undefined ? "—" : row.supports_tools ? "✓" : "✗"}</td>
                    <td>{row.runs === undefined ? "—" : row.diacritics ? "✓" : "✗"}</td>
                    <td>
                      {usable && row.id !== defaultModel && (
                        <button
                          className="button-secondary"
                          disabled={busyId !== null}
                          onClick={async () => {
                            setBusyId(row.id);
                            try {
                              await onUseAsDefault(row.id);
                            } finally {
                              setBusyId(null);
                            }
                          }}
                        >
                          {busyId === row.id ? "..." : "Folosește implicit"}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}
