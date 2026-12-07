import { AgentEvent, AgentReport, AgentStep } from "../api";

/** What the agents are doing, and what they did.
 *
 * A multi-agent generation is 10-30 model calls over a minute or two. With
 * nothing shown, that is a progress counter and a lot of faith — which is
 * most of why a long generation "looks frozen". So every subagent step is
 * streamed to the browser as it happens (`phase: "agent"` events) and
 * grouped here under the unit it belongs to: one row per slide, section or
 * question, with one chip per subagent.
 *
 * After the result arrives the live board is replaced by the report the
 * result itself carries — which slides were corrected, which got a
 * diagram, what the reviewer changed — because that is the part worth
 * keeping on screen while the teacher reads the material.
 */

const STEP_LABELS: Record<string, string> = {
  plan: "plan",
  write: "text",
  notes: "notiță",
  visual: "diagramă",
  draw: "desen",
  free_draw: "desen liber",
  review: "verificare",
  slide: "gata",
  assemble: "asamblare",
};

const STATUS_ICONS: Record<string, string> = {
  start: "…",
  ok: "✓",
  fail: "✕",
  skip: "–",
  off: "○",
};

interface AgentLane {
  agent: string;
  label: string;
  steps: { step: string; status: string; seconds?: number; detail?: string; fallback?: boolean }[];
}

function lanes(events: AgentEvent[]): AgentLane[] {
  const byAgent = new Map<string, AgentLane>();
  for (const event of events) {
    let lane = byAgent.get(event.agent);
    if (!lane) {
      lane = { agent: event.agent, label: event.label || event.agent, steps: [] };
      byAgent.set(event.agent, lane);
    }
    // A step that already started is updated in place, so a lane shows one
    // chip per subagent instead of a growing pair of start/finish entries.
    const existing = lane.steps.find((s) => s.step === event.step && s.status === "start");
    if (existing && event.status !== "start") {
      existing.status = event.status;
      existing.seconds = event.seconds;
      existing.detail = event.detail;
      existing.fallback = event.fallback;
    } else {
      lane.steps.push({
        step: event.step,
        status: event.status,
        seconds: event.seconds,
        detail: event.detail,
        fallback: event.fallback,
      });
    }
  }
  return [...byAgent.values()];
}

export function AgentBoard({ events }: { events: AgentEvent[] }) {
  if (events.length === 0) return null;
  const rows = lanes(events);
  const fellBack = events.some((event) => event.fallback || event.cold);

  return (
    <div className="agent-board">
      <p className="hint">
        Agenți la lucru ({rows.length} unități). Fiecare slide / secțiune / întrebare are agentul lui,
        cu subagenți pentru text, notiță, diagramă și verificare.
      </p>
      {rows.map((lane) => (
        <div key={lane.agent} className="agent-lane">
          <span className="agent-lane-label">{lane.label}</span>
          <span className="agent-lane-steps">
            {lane.steps.map((step, i) => (
              <span
                key={`${step.step}-${i}`}
                className={`agent-chip agent-chip-${step.status}`}
                title={[step.detail, step.seconds ? `${step.seconds}s` : null].filter(Boolean).join(" · ")}
              >
                {STATUS_ICONS[step.status] || "·"} {STEP_LABELS[step.step] || step.step}
                {step.fallback && <span className="agent-chip-fallback" title="model de rezervă">↺</span>}
              </span>
            ))}
          </span>
        </div>
      ))}
      {fellBack && (
        <p className="hint">
          ↺ = pasul a fost făcut de modelul de rezervă, pentru că modelul ales nu a răspuns (vezi
          Setări → Agenți).
        </p>
      )}
    </div>
  );
}

function stepSummary(steps: AgentStep[] | undefined): string {
  if (!steps || steps.length === 0) return "";
  const counts = new Map<string, number>();
  for (const step of steps) {
    const key = `${STEP_LABELS[step.step] || step.step} ${STATUS_ICONS[step.status] || step.status}`;
    counts.set(key, (counts.get(key) || 0) + 1);
  }
  return [...counts.entries()].map(([key, count]) => (count > 1 ? `${key}×${count}` : key)).join(" · ");
}

export function AgentSummary({ report }: { report?: AgentReport }) {
  if (!report || report.pipeline === "single") {
    return report ? (
      <p className="hint agent-summary-single">
        Generat cu un singur apel (agenții sunt opriți în Setări → Agenți).
      </p>
    ) : null;
  }

  const slides = report.slides || [];
  const fixes = slides.flatMap((slide) => slide.fixes.map((fix) => ({ slide: slide.heading, fix })));
  const topFixes = (report.fixes || []).map((fix) => ({ slide: "", fix }));

  return (
    <details className="agent-summary">
      <summary>
        Ce au făcut agenții
        {slides.length > 0 && ` — ${slides.length} slide-uri`}
        {report.diagram_count !== undefined && `, ${report.diagram_count} diagrame`}
        {(report.fix_count ?? fixes.length) > 0 && `, ${report.fix_count ?? fixes.length} corecturi`}
      </summary>

      {slides.length > 0 && (
        <table className="agent-table">
          <tbody>
            {slides.map((slide) => (
              <tr key={slide.index}>
                <td>{slide.index + 1}. {slide.heading}</td>
                <td className="hint">{stepSummary(slide.steps)}</td>
                <td className="hint">{slide.diagram || ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {report.sections && report.sections.length > 0 && (
        <ul className="hint">
          {report.sections.map((section) => (
            <li key={section.index}>
              {section.index + 1}. <strong>{section.heading}</strong>
              {section.role && ` — ${section.role}`}
            </li>
          ))}
        </ul>
      )}

      {report.questions && report.questions.length > 0 && (
        <ul className="hint">
          {report.questions.map((question) => (
            <li key={question.index}>
              {question.index + 1}. {question.target}
              {question.difficulty && ` (${question.difficulty})`}
            </li>
          ))}
        </ul>
      )}

      {report.steps && <p className="hint">{stepSummary(report.steps)}</p>}

      {[...fixes, ...topFixes].length > 0 && (
        <>
          <p className="hint">Corecturi făcute de subagentul de verificare:</p>
          <ul className="hint agent-fixes">
            {[...fixes, ...topFixes].map((entry, i) => (
              <li key={i}>
                {entry.slide && <strong>{entry.slide}: </strong>}
                {entry.fix}
              </li>
            ))}
          </ul>
        </>
      )}
    </details>
  );
}
