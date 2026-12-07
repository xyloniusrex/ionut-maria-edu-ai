import { TerminalSettings } from "../../api";
import { SectionProps } from "./common";
import { NumberBox, Row, SaveBar, Section, Select, Toggle, useDraft, useSaver } from "./controls";

const SHELL_LABELS: Record<string, string> = {
  auto: "Automat (fish dacă există, altfel bash)",
  fish: "fish — sugestii automate și completare",
  bash: "bash — doar completare cu Tab",
};

/** The debug terminal's own preferences. The interesting one is the
 * shell: fish renders its autosuggestions and completions into the pty
 * itself, so they arrive in the browser as ordinary terminal output and
 * keep working inside every program run in the terminal — which a
 * client-side line editor could never do. */
export default function TerminalSection({ settings, onSave, onReset }: SectionProps) {
  const draft = useDraft<TerminalSettings>(settings.terminal.settings);
  const saver = useSaver(() => draft.reset());
  const info = settings.terminal;
  const config = draft.draft;

  return (
    <Section
      title="Terminal de depanare"
      description="Un shell real în containerul backend, deschis din butonul „Terminal debug”. Gândit strict pentru dezvoltare locală — nu e sandbox."
    >
      <Row
        label="Shell"
        hint={
          info.available.includes("fish")
            ? "fish completează automat din istoric: scrie începutul unei comenzi și apasă → ca să accepți sugestia gri."
            : "fish nu e instalat în imaginea curentă. Rulează „docker compose build backend” și apoi „docker compose up -d” ca să îl instalezi."
        }
      >
        <Select
          value={config.shell}
          options={Object.entries(SHELL_LABELS).map(([value, label]) => ({ value, label }))}
          onChange={(value) => draft.set("shell", value)}
        />
      </Row>
      <p className={info.warning ? "hint-error" : "hint"}>
        {info.warning || `Shell folosit acum: ${info.effective}. Disponibile: ${info.available.join(", ") || "niciunul"}.`}
      </p>
      <Row label="Mărimea textului">
        <NumberBox
          value={config.font_size}
          min={9}
          max={24}
          onChange={(value) => draft.set("font_size", value)}
          suffix="px"
        />
      </Row>
      <Toggle
        label="Pre-completează istoricul cu comenzi utile"
        hint="Pe un container nou, istoricul e gol — iar fish sugerează din istoric. Pornit, se scriu o dată comenzile cu care se depanează această aplicație (verificarea cheii, lista de modele, ce s-a salvat pe Desktop)."
        checked={config.seed_history}
        onChange={(value) => draft.set("seed_history", value)}
      />
      <Toggle
        label="Arată memoriile salvate lângă terminal"
        checked={config.show_memories}
        onChange={(value) => draft.set("show_memories", value)}
      />
      <SaveBar
        dirty={draft.dirty}
        saving={saver.saving}
        status={saver.status}
        onSave={() => saver.run(() => onSave({ terminal: config }), "Salvat. Redeschide terminalul ca să se aplice.")}
        onReset={() => saver.run(() => onReset("terminal"), "Valori implicite restaurate.")}
      />
    </Section>
  );
}
