import { AuthorSettings } from "../../api";
import { SectionProps } from "./common";
import { Row, SaveBar, Section, Toggle, useDraft, useSaver } from "./controls";

/** Who made the material.
 *
 * A separate section rather than a field in the deck's house style,
 * because a name is not a look: the same name signs a .pptx, a lesson and
 * a story, and a school that installs this for twelve teachers changes
 * this twelve times while the house style stays shared.
 *
 * The preview comes from the server, already assembled (see
 * services/signature.py). That matters more than it looks: the three
 * fields are joined into one or two lines by rules the teacher cannot see
 * from the form, and showing the result is the difference between
 * configuring a signature and guessing at one.
 */
export default function SignatureSection({ settings, onSave, onReset }: SectionProps) {
  const draft = useDraft<AuthorSettings>(settings.author);
  const saver = useSaver(() => draft.reset());
  const author = draft.draft;

  // What the server would render right now, if nothing had been edited.
  // A draft that hasn't been saved is deliberately not previewed as if it
  // were: the preview's job is to show what the next generated file will
  // actually carry.
  const saved = settings.author_preview;

  return (
    <>
      <Section
        title="Semnătura ta"
        description="Numele care apare pe materialele generate — pe slide-ul de titlu și cel final al prezentărilor, la finalul lecțiilor și poveștilor, și în proprietățile fișierului .pptx (acolo unde Windows arată „Autor”). Lasă numele gol dacă nu vrei nicio semnătură: atunci nu se scrie nimic, nicăieri."
      >
        <Row
          label="Nume"
          hint="Numele tău, așa cum vrei să apară. Gol = fără semnătură."
        >
          <input
            value={author.name}
            placeholder="ex: Maria Ionuț"
            onChange={(e) => draft.set("name", e.target.value)}
          />
        </Row>
        <Row
          label="Titlu / funcție"
          hint="Apare înaintea numelui. Opțional."
        >
          <input
            value={author.title}
            placeholder="ex: Prof. înv. primar"
            onChange={(e) => draft.set("title", e.target.value)}
          />
        </Row>
        <Row label="Școala" hint="Pe un al doilea rând, sub nume. Opțional.">
          <input
            value={author.school}
            placeholder="ex: Școala Gimnazială nr. 7"
            onChange={(e) => draft.set("school", e.target.value)}
          />
        </Row>
        <Row
          label="Formulare"
          hint="Textul dinaintea numelui. Golește-l dacă vrei doar numele, fără nicio introducere."
        >
          <input
            value={author.prefix}
            placeholder="Material realizat de"
            onChange={(e) => draft.set("prefix", e.target.value)}
          />
        </Row>

        <Row label="Unde se semnează" wide>
          <Toggle
            label="Pe prezentări (.pptx)"
            hint="Pe slide-ul de titlu și pe cel final, discret, sub subtitlu."
            checked={author.sign_decks}
            onChange={(value) => draft.set("sign_decks", value)}
          />
          <Toggle
            label="Pe lecții și povești (.md)"
            hint="La finalul textului, după o linie despărțitoare. Dacă ștergi semnătura din editor înainte să salvezi, nu e pusă înapoi."
            checked={author.sign_texts}
            onChange={(value) => draft.set("sign_texts", value)}
          />
        </Row>

        <div className="signature-preview">
          <span className="hint">Cum arată acum, pe materialele generate:</span>
          {saved.length > 0 ? (
            <div className="signature-preview-lines">
              {saved.map((line, i) => (
                <div key={i}>{line}</div>
              ))}
            </div>
          ) : (
            <p className="hint">
              Nimic — momentan materialele nu sunt semnate. Completează numele și salvează.
            </p>
          )}
          {draft.dirty && (
            <p className="hint">
              (Previzualizarea arată ce e salvat pe server, nu ce ai scris acum. Salvează ca să o
              actualizezi.)
            </p>
          )}
        </div>

        <SaveBar
          dirty={draft.dirty}
          saving={saver.saving}
          status={saver.status}
          onSave={() => saver.run(() => onSave({ author }), "Semnătura a fost salvată.")}
          onReset={() => saver.run(() => onReset("author"), "Semnătura a fost ștearsă.")}
          resetLabel="Șterge semnătura"
        />
      </Section>
    </>
  );
}
