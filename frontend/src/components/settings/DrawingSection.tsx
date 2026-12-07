import { SectionProps } from "./common";
import { Section, Toggle, useSaver } from "./controls";

/** The one illustration switch that is a trust decision rather than a
 * preference: whether a drawing subagent may write its own matplotlib
 * code (run in the same sandbox as the animations) instead of only
 * filling one of the five fixed templates. Saved immediately — it is a
 * single toggle with nothing to coordinate. */
export default function DrawingSection({ settings, onSave }: SectionProps) {
  const saver = useSaver();

  return (
    <Section
      title="Desene libere (ilustrații desenate de model)"
      description="Pornit, pentru lucrurile pe care niciun șablon nu le poate desena (părțile unei plante, un triunghi cu laturile marcate, Soarele și planetele, un ceas) modelul scrie singur codul desenului, rulat în același sandbox izolat ca animațiile. Oprit, se folosesc numai cele cinci șabloane fixe (grafic, etape, părți, calcul, harta României), care nu depind deloc de codul scris de model."
    >
      <Toggle
        label="Permite desene libere"
        checked={settings.drawing.free_drawing}
        onChange={(value) =>
          saver.run(() => onSave({ drawing: { free_drawing: value } }), "Setarea a fost salvată.")
        }
      />
      {saver.status && (
        <p className={saver.status.isError ? "hint-error" : "hint-ok"}>{saver.status.text}</p>
      )}
      <p className="hint">
        Ce șabloane poate folosi fiecare materie se alege separat, în Setări → Materii → „Diagrame
        permise”.
      </p>
    </Section>
  );
}
