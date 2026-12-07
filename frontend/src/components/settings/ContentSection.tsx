import { QuizSettings, TextSettings } from "../../api";
import { DIFFICULTY_LABELS, SectionProps } from "./common";
import { NumberBox, RangeBoxes, Row, SaveBar, Section, Select, Toggle, useDraft, useSaver } from "./controls";

/** The deck section's counterparts for the other skill families.
 *
 * Length and structure for lessons/stories used to be hardcoded in their
 * prompt strings ("150-250 de cuvinte", a recap section, one reflection
 * question), and a quiz was always exactly five questions with three
 * options. Those are precisely the things a teacher wants different for a
 * five-minute recap and for a full lesson, so they are settings now —
 * read by each pipeline's planner and by every section/question agent.
 */
export default function ContentSection({ settings, onSave, onReset }: SectionProps) {
  const text = useDraft<TextSettings>(settings.text);
  const quiz = useDraft<QuizSettings>(settings.quiz);
  const textSaver = useSaver(() => text.reset());
  const quizSaver = useSaver(() => quiz.reset());

  return (
    <>
      <Section
        title="Lecții și povești"
        description="Cât de lung și cât de structurat e textul generat. Cu agenții porniți, numărul de secțiuni e și numărul de agenți care scriu în paralel."
      >
        <Row label="Număr de secțiuni" hint="Câte părți are materialul: introducere, noțiune, exemplu, exercițiu, recapitulare.">
          <RangeBoxes
            low={text.draft.sections_min}
            high={text.draft.sections_max}
            min={1}
            max={10}
            onChange={(low, high) => text.patch({ sections_min: low, sections_max: high })}
          />
        </Row>
        <Row label="Lungime totală">
          <RangeBoxes
            low={text.draft.words_min}
            high={text.draft.words_max}
            min={50}
            max={2000}
            onChange={(low, high) => text.patch({ words_min: low, words_max: high })}
          />
          <span className="hint">cuvinte</span>
        </Row>
        <Toggle
          label="Secțiune „Să ținem minte”"
          hint="2-3 idei esențiale la final."
          checked={text.draft.include_recap}
          onChange={(value) => text.set("include_recap", value)}
        />
        <Toggle
          label="Întrebare de reflecție"
          checked={text.draft.include_question}
          onChange={(value) => text.set("include_question", value)}
        />
        <Toggle
          label="Ilustrație generată automat"
          hint="Un subagent decide dacă o diagramă ajută textul și o desenează. Oprită, lecțiile se generează mai repede."
          checked={text.draft.include_illustration}
          onChange={(value) => text.set("include_illustration", value)}
        />
        <SaveBar
          dirty={text.dirty}
          saving={textSaver.saving}
          status={textSaver.status}
          onSave={() => textSaver.run(() => onSave({ text: text.draft }), "Salvat.")}
          onReset={() => textSaver.run(() => onReset("text"), "Valori implicite restaurate.")}
        />
      </Section>

      <Section title="Quiz-uri" description="Câte întrebări, câte variante, și cât de greu.">
        <Row label="Număr de întrebări" hint="Cu agenții porniți, fiecare întrebare e scrisă de agentul ei.">
          <NumberBox
            value={quiz.draft.questions}
            min={2}
            max={20}
            onChange={(value) => quiz.set("questions", value)}
          />
        </Row>
        <Row label="Variante per întrebare">
          <NumberBox value={quiz.draft.options} min={2} max={5} onChange={(value) => quiz.set("options", value)} />
        </Row>
        <Row label="Dificultate">
          <Select
            value={quiz.draft.difficulty}
            options={settings.quiz_difficulties.map((d) => ({ value: d, label: DIFFICULTY_LABELS[d] || d }))}
            onChange={(value) => quiz.set("difficulty", value)}
          />
        </Row>
        <Toggle
          label="Explicații pentru răspunsul corect"
          hint="Afișate elevului după ce răspunde, în pagina de quiz."
          checked={quiz.draft.include_explanations}
          onChange={(value) => quiz.set("include_explanations", value)}
        />
        <SaveBar
          dirty={quiz.dirty}
          saving={quizSaver.saving}
          status={quizSaver.status}
          onSave={() => quizSaver.run(() => onSave({ quiz: quiz.draft }), "Salvat.")}
          onReset={() => quizSaver.run(() => onReset("quiz"), "Valori implicite restaurate.")}
        />
      </Section>
    </>
  );
}
