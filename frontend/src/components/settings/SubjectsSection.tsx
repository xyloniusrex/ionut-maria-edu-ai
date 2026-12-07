import { useEffect, useState } from "react";

import { fetchModels, ModelInfo, SubjectOverrides } from "../../api";
import { GRADE_LABELS, SectionProps } from "./common";
import {
  ChipPicker,
  RangeBoxes,
  Row,
  SaveBar,
  Section,
  Select,
  Toggle,
  useDraft,
  useSaver,
} from "./controls";

/** Per-subject fine tuning: one subject at a time, with everything the
 * code already knows about it shown next to what you can change.
 *
 * The profile's own rules and vocabulary are displayed read-only above the
 * override fields on purpose. They are the reason a maths slide contains a
 * number and a geography slide names a real place, and a teacher adding
 * "scrie mai multe exemple" needs to see what is already being asked
 * before adding to it — otherwise every override is written blind.
 *
 * Every field's empty value means inherit (see
 * settings_store.SUBJECT_OVERRIDE_DEFAULTS), so tuning one subject
 * changes nothing about the others.
 */
export default function SubjectsSection({ settings, onSave, onReset }: SectionProps) {
  const manifest = settings.subjects;
  const [selectedId, setSelectedId] = useState(manifest.subjects[0]?.id || "");
  const [models, setModels] = useState<ModelInfo[]>([]);

  const profile = manifest.subjects.find((s) => s.id === selectedId) || manifest.subjects[0];
  const stored = manifest.overrides[selectedId] || manifest.override_defaults;
  const draft = useDraft<SubjectOverrides>(stored);
  const saver = useSaver(() => draft.reset());

  useEffect(() => {
    fetchModels()
      .then((data) => setModels(data.models))
      .catch(() => setModels([]));
  }, []);

  // Switching subject must not carry a half-edited draft across.
  useEffect(() => {
    draft.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  if (!profile) return null;
  const overrides = draft.draft;

  const styleOptions = (key: "tone" | "length" | "detail") => {
    const group = settings.style_groups.find((g) => g.key === key);
    return [
      { value: "", label: "Ca valoarea implicită" },
      ...(group?.choices || []),
    ];
  };

  return (
    <>
      <Section
        title="Materia"
        description="Alege materia pe care o ajustezi. Fiecare materie își păstrează propriile setări; restul rămân neschimbate."
      >
        <div className="chip-picker">
          {manifest.subjects.map((subject) => {
            const tuned = JSON.stringify(manifest.overrides[subject.id]) !== JSON.stringify(manifest.override_defaults);
            return (
              <button
                key={subject.id}
                type="button"
                className={subject.id === selectedId ? "chip chip-on" : "chip"}
                onClick={() => setSelectedId(subject.id)}
              >
                {subject.emoji} {subject.label}
                {tuned && <span className="chip-dot" title="are setări proprii" />}
              </button>
            );
          })}
        </div>
      </Section>

      <Section title={`${profile.emoji} ${profile.label}`} description={profile.focus}>
        <div className="subject-facts">
          <p className="hint">
            <strong>Clase:</strong> {profile.grades.map((g) => GRADE_LABELS[g]).join(", ")}
          </p>
          <details>
            <summary>Regulile de scriere ale materiei ({profile.writing_rules.length})</summary>
            <ul className="hint">
              {profile.writing_rules.map((rule, i) => (
                <li key={i}>{rule}</li>
              ))}
            </ul>
          </details>
          {profile.vocabulary.length > 0 && (
            <details>
              <summary>Termeni încurajați ({profile.vocabulary.length})</summary>
              <p className="hint">{profile.vocabulary.join(", ")}</p>
            </details>
          )}
          {profile.avoid.length > 0 && (
            <details>
              <summary>Noțiuni evitate ({profile.avoid.length})</summary>
              <p className="hint">{profile.avoid.join(", ")}</p>
            </details>
          )}
          <p className="hint">
            <strong>Exemple potrivite:</strong> {profile.example_hint}
          </p>
        </div>
      </Section>

      <Section
        title="Ajustări pentru această materie"
        description="Tot ce lași gol (sau pe zero) se moștenește din setările generale."
      >
        <Toggle
          label="Materie disponibilă"
          hint="Oprită, nu mai apare în selectorul din bara din stânga."
          checked={overrides.enabled}
          onChange={(value) => draft.set("enabled", value)}
        />
        <Row label="Alt nume afișat" hint="Gol = numele implicit. Folosește-l dacă în școala ta materia se numește altfel.">
          <input
            type="text"
            placeholder={profile.label}
            value={overrides.label}
            onChange={(e) => draft.set("label", e.target.value)}
          />
        </Row>
        <Row label="Model" hint="Gol = modelul ales la generare. Fixează un model dacă unul anume scrie vizibil mai bine la materia asta.">
          <Select
            value={overrides.model}
            options={[
              { value: "", label: "Modelul ales la generare" },
              ...models.map((m) => ({ value: m.id, label: m.label })),
            ]}
            onChange={(value) => draft.set("model", value)}
          />
        </Row>
        <Row label="Temă de culoare" hint="Gol = paleta proprie a materiei (sau ce e fixat în „Prezentări”).">
          <Select
            value={overrides.theme}
            options={[{ value: "", label: "Paleta materiei" }, ...settings.deck_theme_choices]}
            onChange={(value) => draft.set("theme", value)}
          />
        </Row>
        {(["tone", "length", "detail"] as const).map((key) => (
          <Row
            key={key}
            label={settings.style_groups.find((g) => g.key === key)?.label || key}
            hint="Se aplică doar la această materie, și numai dacă nu alegi altceva la generare."
          >
            <Select value={overrides[key]} options={styleOptions(key)} onChange={(value) => draft.set(key, value)} />
          </Row>
        ))}
        <Row label="Slide-uri (doar la această materie)" hint="0 = ca în „Prezentări”.">
          <RangeBoxes
            low={overrides.slides_min}
            high={overrides.slides_max}
            min={0}
            max={30}
            onChange={(low, high) => draft.patch({ slides_min: low, slides_max: high })}
          />
        </Row>
        <Row label="Idei pe slide" hint="0 = ca în „Prezentări”.">
          <RangeBoxes
            low={overrides.bullets_min}
            high={overrides.bullets_max}
            min={0}
            max={10}
            onChange={(low, high) => draft.patch({ bullets_min: low, bullets_max: high })}
          />
        </Row>
        <Row
          label="Diagrame permise"
          hint="Ce poate desena subagentul de ilustrații la această materie. Nimic selectat = lista implicită a materiei."
          wide
        >
          <ChipPicker
            options={manifest.visual_templates}
            selected={overrides.visual_templates}
            onChange={(values) => draft.set("visual_templates", values)}
            emptyLabel={`implicit: ${profile.visual_templates.join(", ")}`}
          />
        </Row>
        <Row
          label="Rolurile slide-urilor"
          hint="Succesiunea pedagogică după care arhitectul planifică prezentarea. Nimic selectat = succesiunea implicită a materiei."
          wide
        >
          <ChipPicker
            options={manifest.slide_roles}
            selected={overrides.slide_arc}
            onChange={(values) => draft.set("slide_arc", values)}
            emptyLabel={`implicit: ${profile.slide_arc.join(" → ")}`}
          />
        </Row>
        <Row label="Cerință suplimentară" hint="O instrucțiune în plus, trimisă numai la această materie." wide>
          <textarea
            rows={2}
            placeholder="Ex: la fiecare material, leagă noțiunea de un experiment pe care copilul îl poate face acasă."
            value={overrides.extra_prompt}
            onChange={(e) => draft.set("extra_prompt", e.target.value)}
          />
        </Row>
        <Row label="Reguli de scriere în plus" hint="Una pe linie. Se adaugă la regulile materiei, nu le înlocuiesc." wide>
          <textarea
            rows={2}
            placeholder={"Ex: scrie numerele și în litere\nEx: folosește doar unități metrice"}
            value={overrides.rules_extra}
            onChange={(e) => draft.set("rules_extra", e.target.value)}
          />
        </Row>
        <Row label="Termeni de folosit" hint="Separați prin virgulă. Se adaugă la vocabularul materiei." wide>
          <textarea
            rows={2}
            placeholder="ex: bețișoare, riglă gradată, numărătoare"
            value={overrides.vocabulary_extra}
            onChange={(e) => draft.set("vocabulary_extra", e.target.value)}
          />
        </Row>
        <Row label="Termeni de evitat" hint="Separați prin virgulă." wide>
          <textarea
            rows={2}
            placeholder="ex: ecuație, variabilă"
            value={overrides.avoid_extra}
            onChange={(e) => draft.set("avoid_extra", e.target.value)}
          />
        </Row>
        <SaveBar
          dirty={draft.dirty}
          saving={saver.saving}
          status={saver.status}
          saveLabel={`Salvează pentru ${profile.label}`}
          resetLabel="Șterge ajustările"
          onSave={() => saver.run(() => onSave({ subjects: { [profile.id]: overrides } }), "Salvat.")}
          onReset={() => saver.run(() => onReset("subject", profile.id), "Ajustările au fost șterse.")}
        />
      </Section>
    </>
  );
}
