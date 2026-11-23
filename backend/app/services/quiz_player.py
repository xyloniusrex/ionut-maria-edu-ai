"""Renders a standalone, self-contained HTML page that plays a generated
quiz interactively (one question at a time, immediate feedback, final
score) — meant to be opened in its own tab and projected/handed to a
student, as opposed to the teacher-facing editor in the main app."""

import json

_TEMPLATE = """<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>__TITLE__</title>
<style>
  :root {
    --bg: #fff8e7;
    --card: #ffffff;
    --ink: #2b2250;
    --purple: #6c5ce7;
    --teal: #0ea893;
    --pink: #ff6fa0;
    --yellow: #ffb800;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    background: linear-gradient(135deg, #fff8e7, #ffe9f3);
    color: var(--ink);
    font-family: "Comic Sans MS", "Trebuchet MS", system-ui, sans-serif;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 24px;
  }
  .card {
    background: var(--card);
    border-radius: 24px;
    box-shadow: 0 20px 50px rgba(108, 92, 231, 0.25);
    padding: 36px;
    max-width: 680px;
    width: 100%;
  }
  h1 { margin: 0 0 4px; font-size: 1.6rem; color: var(--purple); }
  .progress { color: #8a84b0; font-weight: 700; margin-bottom: 20px; }
  .question { font-size: 1.3rem; font-weight: 700; margin-bottom: 20px; line-height: 1.4; }
  .options { display: flex; flex-direction: column; gap: 12px; }
  button.option {
    text-align: left;
    font-size: 1.05rem;
    font-family: inherit;
    border: 3px solid #e4defa;
    background: #faf9ff;
    border-radius: 14px;
    padding: 14px 18px;
    cursor: pointer;
    color: var(--ink);
  }
  button.option:hover:not(:disabled) { border-color: var(--purple); }
  button.option:disabled { cursor: default; }
  button.option.correct { background: #e3fbf3; border-color: var(--teal); }
  button.option.wrong { background: #ffeef4; border-color: var(--pink); }
  .explanation {
    margin-top: 18px;
    background: #fff6e0;
    border-radius: 12px;
    padding: 14px 16px;
    font-size: 0.98rem;
    display: none;
  }
  .explanation.show { display: block; }
  .next-row { margin-top: 24px; text-align: right; }
  button.next {
    font-family: inherit;
    font-size: 1rem;
    font-weight: 700;
    background: linear-gradient(135deg, var(--teal), #06c79c);
    color: white;
    border: none;
    border-radius: 999px;
    padding: 12px 24px;
    cursor: pointer;
    display: none;
  }
  button.next.show { display: inline-block; }
  .result { text-align: center; }
  .result .score { font-size: 3rem; font-weight: 800; color: var(--purple); margin: 12px 0; }
  .result .emoji { font-size: 3.5rem; }
  button.retry {
    font-family: inherit;
    font-size: 1rem;
    font-weight: 700;
    background: linear-gradient(135deg, var(--purple), #8b7bff);
    color: white;
    border: none;
    border-radius: 999px;
    padding: 12px 24px;
    cursor: pointer;
    margin-top: 16px;
  }
</style>
</head>
<body>
  <div class="card" id="app"></div>

  <script type="application/json" id="quiz-data">__QUIZ_JSON__</script>
  <script>
    const quiz = JSON.parse(document.getElementById("quiz-data").textContent);
    const app = document.getElementById("app");
    let current = 0;
    let score = 0;
    let answered = false;

    function render() {
      if (current >= quiz.questions.length) {
        renderResult();
        return;
      }
      const q = quiz.questions[current];
      answered = false;
      app.innerHTML = `
        <h1>${quiz.title || "Quiz"}</h1>
        <div class="progress">Întrebarea ${current + 1} din ${quiz.questions.length} · Scor: ${score}</div>
        <div class="question">${q.question}</div>
        <div class="options">
          ${q.options.map((opt, i) => `<button class="option" data-i="${i}">${opt}</button>`).join("")}
        </div>
        <div class="explanation" id="explanation">💡 ${q.explanation || ""}</div>
        <div class="next-row"><button class="next" id="next-btn">Următoarea întrebare →</button></div>
      `;
      app.querySelectorAll("button.option").forEach((btn) => {
        btn.addEventListener("click", () => selectOption(parseInt(btn.dataset.i, 10)));
      });
      document.getElementById("next-btn").addEventListener("click", () => {
        current += 1;
        render();
      });
    }

    function selectOption(i) {
      if (answered) return;
      answered = true;
      const q = quiz.questions[current];
      const buttons = app.querySelectorAll("button.option");
      buttons.forEach((btn) => (btn.disabled = true));
      buttons[i].classList.add(i === q.correct_index ? "correct" : "wrong");
      if (i !== q.correct_index) {
        buttons[q.correct_index].classList.add("correct");
      } else {
        score += 1;
      }
      if (q.explanation) {
        document.getElementById("explanation").classList.add("show");
      }
      document.getElementById("next-btn").classList.add("show");
    }

    function renderResult() {
      const total = quiz.questions.length;
      const pct = total ? score / total : 0;
      const emoji = pct === 1 ? "🏆" : pct >= 0.7 ? "🌟" : pct >= 0.4 ? "👍" : "💪";
      const msg =
        pct === 1
          ? "Perfect! Ai răspuns corect la toate întrebările!"
          : pct >= 0.7
          ? "Foarte bine! Ești pe drumul cel bun."
          : pct >= 0.4
          ? "Bine! Mai exersează puțin și vei fi expert."
          : "Hai să mai exersăm — poți mai mult!";
      app.innerHTML = `
        <div class="result">
          <div class="emoji">${emoji}</div>
          <h1>${quiz.title || "Quiz"}</h1>
          <div class="score">${score} / ${total}</div>
          <p>${msg}</p>
          <button class="retry" id="retry-btn">🔄 Încearcă din nou</button>
        </div>
      `;
      document.getElementById("retry-btn").addEventListener("click", () => {
        current = 0;
        score = 0;
        render();
      });
    }

    render();
  </script>
</body>
</html>
"""


def render_quiz_player_html(quiz: dict) -> str:
    title = (quiz.get("title") or "Quiz").replace("</", "<\\/")
    payload = json.dumps(quiz, ensure_ascii=False).replace("</script>", "<\\/script>")
    return _TEMPLATE.replace("__TITLE__", title).replace("__QUIZ_JSON__", payload)
