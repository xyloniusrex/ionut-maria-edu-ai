import { useState } from "react";

import { Quiz, QuizQuestion, quizPlayerUrl, saveEdit } from "../../api";
import ExportActions from "../ExportActions";

interface Props {
  quiz: Quiz;
  savedPath: string | null;
  displayPath: string | null;
}

function emptyQuestion(): QuizQuestion {
  return { question: "", options: ["", ""], correct_index: 0, explanation: "" };
}

export default function QuizEditor({ quiz, savedPath, displayPath }: Props) {
  const [title, setTitle] = useState(quiz.title);
  const [questions, setQuestions] = useState<QuizQuestion[]>(quiz.questions);
  const [path, setPath] = useState(savedPath);
  const [display, setDisplay] = useState(displayPath);
  const [status, setStatus] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  function updateQuestion(i: number, patch: Partial<QuizQuestion>) {
    setQuestions((qs) => qs.map((q, idx) => (idx === i ? { ...q, ...patch } : q)));
  }

  function updateOption(qi: number, oi: number, text: string) {
    setQuestions((qs) =>
      qs.map((q, idx) =>
        idx === qi ? { ...q, options: q.options.map((o, j) => (j === oi ? text : o)) } : q
      )
    );
  }

  function addOption(qi: number) {
    setQuestions((qs) =>
      qs.map((q, idx) => (idx === qi ? { ...q, options: [...q.options, ""] } : q))
    );
  }

  function removeOption(qi: number, oi: number) {
    setQuestions((qs) =>
      qs.map((q, idx) => {
        if (idx !== qi) return q;
        const options = q.options.filter((_, j) => j !== oi);
        const correct_index =
          q.correct_index >= options.length ? 0 : q.correct_index > oi ? q.correct_index - 1 : q.correct_index;
        return { ...q, options, correct_index };
      })
    );
  }

  function addQuestion() {
    setQuestions((qs) => [...qs, emptyQuestion()]);
  }

  function removeQuestion(i: number) {
    setQuestions((qs) => qs.filter((_, idx) => idx !== i));
  }

  async function handleSave() {
    if (!path) return;
    setSaving(true);
    setStatus(null);
    try {
      const res = await saveEdit({ path, content_type: "quiz", quiz: { title, questions } });
      setPath(res.saved_path);
      setDisplay(res.display_path);
      setStatus("Salvat.");
    } catch (err: any) {
      setStatus(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="editor">
      {path && (
        <a
          className="launch-quiz-btn"
          href={quizPlayerUrl(path)}
          target="_blank"
          rel="noreferrer"
        >
          Lansează quiz-ul interactiv (pentru elevi)
        </a>
      )}

      <div className="field">
        <label>Titlu quiz</label>
        <input value={title} onChange={(e) => setTitle(e.target.value)} />
      </div>

      {questions.map((q, qi) => (
        <div className="quiz-edit-card" key={qi}>
          <div className="card-head">
            <strong>Întrebarea {qi + 1}</strong>
            <button className="button-secondary button-small" onClick={() => removeQuestion(qi)}>
              Șterge întrebarea
            </button>
          </div>
          <textarea
            rows={2}
            value={q.question}
            onChange={(e) => updateQuestion(qi, { question: e.target.value })}
          />
          {q.options.map((opt, oi) => (
            <div className="quiz-edit-option" key={oi}>
              <input
                type="radio"
                checked={q.correct_index === oi}
                onChange={() => updateQuestion(qi, { correct_index: oi })}
                title="Răspuns corect"
              />
              <input
                className="quiz-edit-option-text"
                value={opt}
                onChange={(e) => updateOption(qi, oi, e.target.value)}
              />
              <button
                className="button-secondary button-small"
                onClick={() => removeOption(qi, oi)}
                disabled={q.options.length <= 2}
              >
                ✕
              </button>
            </div>
          ))}
          <button className="button-secondary button-small" onClick={() => addOption(qi)}>
            + Opțiune
          </button>
          <textarea
            rows={2}
            placeholder="Explicație (opțional)"
            value={q.explanation || ""}
            onChange={(e) => updateQuestion(qi, { explanation: e.target.value })}
          />
        </div>
      ))}

      <div className="button-row">
        <button className="button-secondary" onClick={addQuestion}>
          + Întrebare
        </button>
        <button onClick={handleSave} disabled={saving || !path}>
          {saving ? "Se salvează..." : "Salvează modificările"}
        </button>
      </div>
      <ExportActions artifact={{ path, displayPath: display, kind: "quiz" }} status={status} />
    </div>
  );
}
