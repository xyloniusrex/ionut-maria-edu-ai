import { DeckSettings } from "../../api";
import { FONT_CHOICES, SectionProps } from "./common";
import { NumberBox, RangeBoxes, Row, SaveBar, Section, Select, Toggle, useDraft, useSaver } from "./controls";

/** The house style every generated .pptx is rendered with: the look
 * (theme, font, colors) and the structure (slide and bullet counts, which
 * standard slides exist).
 *
 * Read server-side at generation time in two places — the prompt (how
 * many slides to plan for) and the .pptx builder (how it renders) — so a
 * change here applies to every deck made afterwards. Field list, bounds
 * and defaults all come from the server (settings_store.DECK_DEFAULTS),
 * so adding a house-style field later means editing one dict there plus
 * one row here. A subject can override the counts and the theme for
 * itself (Setări → Materii).
 */
export default function DeckSection({ settings, onSave, onReset }: SectionProps) {
  const draft = useDraft<DeckSettings>(settings.deck);
  const saver = useSaver(() => draft.reset());

  const deck = draft.draft;

  function colorRow(label: string, key: "primary_color" | "accent_color", fallback: string) {
    const value = deck[key];
    return (
      <Row label={label} hint="Suprascrie culoarea temei (ex. culorile școlii). Gol = culoarea temei.">
        <input
          type="color"
          className="deck-color"
          value={value || fallback}
          onChange={(e) => draft.set(key, e.target.value.toUpperCase())}
        />
        <span className="hint">{value || "din temă"}</span>
        {value && (
          <button className="button-secondary button-small" onClick={() => draft.set(key, "")}>
            Fără
          </button>
        )}
      </Row>
    );
  }

  return (
    <>
      <Section
        title="Cum arată prezentările"
        description="Se aplică la fiecare prezentare generată de acum înainte, ca toate să arate la fel. Lasă tema pe „Automat” dacă vrei culori potrivite materiei fiecărei lecții."
      >
        <Row label="Temă de culoare" hint="„Automat” = paleta materiei alese la generare.">
          <Select
            value={deck.theme}
            options={settings.deck_theme_choices}
            onChange={(value) => draft.set("theme", value)}
          />
        </Row>
        {colorRow("Culoare principală", "primary_color", "#3F37C9")}
        {colorRow("Culoare accent", "accent_color", "#FFB800")}
        <Row label="Font" hint="Un font care nu există pe calculatorul tău e înlocuit silențios de PowerPoint.">
          <Select
            value={deck.font}
            options={FONT_CHOICES.map((f) => ({ value: f, label: f }))}
            onChange={(value) => draft.set("font", value)}
          />
        </Row>
        <Row
          label="Mărime text"
          hint="Mărimea MAXIMĂ. Dacă textul unui slide nu încape, e micșorat automat pas cu pas până la 11pt, iar editorul arată mărimea reală."
        >
          <NumberBox
            value={deck.body_font_size}
            min={10}
            max={40}
            onChange={(value) => draft.set("body_font_size", value)}
            suffix="pt"
          />
        </Row>
      </Section>

      <Section
        title="Structura prezentărilor"
        description="Intervalele cerute arhitectului de prezentare, și slide-urile standard."
      >
        <Row label="Număr de slide-uri">
          <RangeBoxes
            low={deck.slides_min}
            high={deck.slides_max}
            min={1}
            max={30}
            onChange={(low, high) => draft.patch({ slides_min: low, slides_max: high })}
          />
        </Row>
        <Row label="Idei pe slide">
          <RangeBoxes
            low={deck.bullets_min}
            high={deck.bullets_max}
            min={1}
            max={10}
            onChange={(low, high) => draft.patch({ bullets_min: low, bullets_max: high })}
          />
        </Row>
        <Toggle
          label="Notițe pentru profesor"
          hint="Linia „> ...” per slide. Oprită, subagentul de notițe nici nu mai rulează."
          checked={deck.include_notes}
          onChange={(value) => draft.set("include_notes", value)}
        />
        <Toggle
          label="Diagrame generate automat"
          hint="Oprite, prezentarea se generează vizibil mai repede, doar cu text."
          checked={deck.include_diagrams}
          onChange={(value) => draft.set("include_diagrams", value)}
        />
        <Toggle
          label="Slide final („Mulțumim!”)"
          checked={deck.include_closing_slide}
          onChange={(value) => draft.set("include_closing_slide", value)}
        />
        <Toggle
          label="Numerotarea slide-urilor"
          checked={deck.show_slide_numbers}
          onChange={(value) => draft.set("show_slide_numbers", value)}
        />
        <SaveBar
          dirty={draft.dirty}
          saving={saver.saving}
          status={saver.status}
          onSave={() => saver.run(() => onSave({ deck: deck }), "Stilul prezentărilor a fost salvat.")}
          onReset={() => saver.run(() => onReset("deck"), "Stilul a revenit la valorile implicite.")}
        />
      </Section>
    </>
  );
}
