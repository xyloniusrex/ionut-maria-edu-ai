import { Quiz } from "../api";

export type PreviewResult =
  | { kind: "text"; text: string }
  | { kind: "quiz"; quiz: Quiz }
  | { kind: "animation"; html: string }
  | { kind: "presentation"; filename: string }
  | null;

interface Props {
  result: PreviewResult;
  loading: boolean;
  error: string | null;
}

export default function PreviewPane({ result, loading, error }: Props) {
  if (loading) {
    return (
      <div className="preview preview-empty">
        <div className="spinner" />
        <p>Modelul generează conținutul... 🎨</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="preview preview-empty">
        <p className="hint-error">⚠️ {error}</p>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="preview preview-empty">
        <p>Alege opțiunile din stânga și apasă „Generează” pentru a vedea rezultatul aici.</p>
      </div>
    );
  }

  if (result.kind === "text") {
    return (
      <div className="preview preview-text">
        {result.text.split("\n").map((line, i) => (
          <p key={i}>{line}</p>
        ))}
      </div>
    );
  }

  if (result.kind === "quiz") {
    return (
      <div className="preview preview-quiz">
        <h3>{result.quiz.title}</h3>
        {result.quiz.questions.map((q, i) => (
          <div className="quiz-question" key={i}>
            <p className="quiz-q">
              {i + 1}. {q.question}
            </p>
            <ul>
              {q.options.map((opt, j) => (
                <li key={j} className={j === q.correct_index ? "quiz-correct" : ""}>
                  {opt}
                  {j === q.correct_index && <span className="quiz-check"> ✓</span>}
                </li>
              ))}
            </ul>
            {q.explanation && <p className="quiz-explanation">💡 {q.explanation}</p>}
          </div>
        ))}
      </div>
    );
  }

  if (result.kind === "animation") {
    return (
      <div className="preview preview-animation">
        <iframe
          title="Animație educațională"
          sandbox="allow-scripts"
          srcDoc={result.html}
          className="animation-frame"
        />
      </div>
    );
  }

  if (result.kind === "presentation") {
    return (
      <div className="preview preview-empty">
        <p>✅ Prezentarea „{result.filename}” a fost descărcată.</p>
      </div>
    );
  }

  return null;
}
