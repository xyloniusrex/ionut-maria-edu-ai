import { useState } from "react";

import { Quiz, QuizQuestion, quizPlayerUrl, RefineContext, saveEdit } from "../../api";
import ArtifactSource from "../ArtifactSource";
import ExportActions from "../ExportActions";
import FollowUpPanel from "../FollowUpPanel";

interface Props {
  quiz: Quiz;
  refineContext: RefineContext | null;
  savedPath: string | null;
  displayPath: string | null;
}

/** Whatever came out of the JSON panel or the follow-up agent, checked
 * before it replaces editor state. The quiz player and the saved file
 * both assume `correct_index` points at a real option, so a quiz that
 * fails that is rejected here rather than written out. */
function asQuiz(value: any): Quiz {
  if (!value || typeof value !== "object") throw new Error("Structura trebuie să fie un obiect.");
  const questions = Array.isArray(value.questions) ? value.questions : null;
  if (!questions || questions.length === 0) throw new Error('Lipsește lista "questions".');
  return {
    title: String(value.title ?? ""),
    questions: questions.map((raw: any, i: number) => {
      const options = Array.isArray(raw?.options) ? raw.options.map((o: any) => String(o)) : [];
      if (options.length < 2) throw new Error(`Întrebarea ${i + 1} are mai puțin de două variante.`);
      const correct = Number(raw?.correct_index);
      if (!Number.isInteger(correct) || correct < 0 || correct >= options.length) {
        throw new Error(`Întrebarea ${i + 1}: "correct_index" nu arată spre o variantă existentă.`);
      }
      return {
        question: String(raw?.question ?? ""),
        options,
        correct_index: correct,
        explanation: raw?.explanation ? String(raw.explanation) : undefined,
      };
    }),
  };
}

function emptyQuestion(): QuizQuestion {
  return { question: "", options: ["", ""], correct_index: 0, explanation: "" };
}

export default function QuizEditor({ quiz, refineContext, savedPath, displayPath }: Props) {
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

      <FollowUpPanel
        context={refineContext}
        artifact={() => ({ quiz: { title, questions } })}
        onApply={(artifact) => {
          if (!artifact.quiz) return;
          const next = asQuiz(artifact.quiz);
          setTitle(next.title);
          setQuestions(next.questions);
        }}
        placeholder="Ex: scoate ultima întrebare · fă întrebarea 2 mai grea · adaugă o întrebare despre scădere"
      />

      <ArtifactSource
        value={{ title, questions }}
        onApply={(parsed) => {
          const next = asQuiz(parsed);
          setTitle(next.title);
          setQuestions(next.questions);
        }}
      />

      <ExportActions artifact={{ path, displayPath: display, kind: "quiz" }} status={status} />
    </div>
  );
}
