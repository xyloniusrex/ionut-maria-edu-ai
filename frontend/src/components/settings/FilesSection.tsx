import { useState } from "react";

import { PluginInfo, PluginSettingsValues } from "../../api";
import { FRONTEND_PLUGINS } from "../../plugins/registry";
import { SectionProps } from "./common";
import { Row, SaveBar, Section, useSaver } from "./controls";

/** Renders one backend plugin's settings fields straight from its declared
 * `settings_schema` — adding a 2nd/3rd backend plugin needs zero changes
 * here, only a new module under `app/plugins/`. */
function PluginFields({
  plugin,
  values,
  onSave,
}: {
  plugin: PluginInfo;
  values: PluginSettingsValues;
  onSave: (patch: Record<string, string>) => Promise<void>;
}) {
  const [inputs, setInputs] = useState<Record<string, string>>(() => {
    const initial: Record<string, string> = {};
    for (const field of plugin.settings_schema) {
      const v = values[field.key];
      initial[field.key] = typeof v === "string" ? v : "";
    }
    return initial;
  });
  const saver = useSaver();

  function hasStoredValue(key: string): boolean {
    const v = values[key];
    return typeof v === "object" && v !== null && v.has_value;
  }

  async function handleSave() {
    const patch: Record<string, string> = {};
    for (const field of plugin.settings_schema) {
      // Password fields: only send if the teacher typed a new value — an
      // empty input means "leave the stored secret alone", not "clear it"
      // (clearing has its own explicit button).
      if (field.kind === "password") {
        if (inputs[field.key]) patch[field.key] = inputs[field.key];
      } else {
        patch[field.key] = inputs[field.key];
      }
    }
    await saver.run(async () => {
      await onSave(patch);
      setInputs((prev) => {
        const next = { ...prev };
        for (const field of plugin.settings_schema) if (field.kind === "password") next[field.key] = "";
        return next;
      });
    }, `${plugin.label} salvat.`);
  }

  return (
    <Section title={plugin.label} description={plugin.description}>
      {plugin.settings_schema.map((field) => (
        <Row key={field.key} label={field.label} hint={field.help}>
          <input
            type={field.kind === "password" ? "password" : "text"}
            placeholder={
              field.kind === "password" && hasStoredValue(field.key) ? "•••••••• (salvat)" : field.placeholder
            }
            value={inputs[field.key] || ""}
            onChange={(e) => setInputs((prev) => ({ ...prev, [field.key]: e.target.value }))}
          />
          {field.kind === "password" && hasStoredValue(field.key) && (
            <button
              className="button-secondary button-small"
              onClick={() => saver.run(() => onSave({ [field.key]: "" }), "Șters.")}
              disabled={saver.saving}
            >
              Șterge
            </button>
          )}
        </Row>
      ))}
      <div className="settings-savebar">
        <button onClick={handleSave} disabled={saver.saving}>
          {saver.saving ? "Se salvează..." : `Salvează ${plugin.label}`}
        </button>
        {plugin.configured && <span className="hint-ok">Configurat</span>}
        {saver.status && (
          <span className={saver.status.isError ? "hint-error" : "hint-ok"}>{saver.status.text}</span>
        )}
      </div>
    </Section>
  );
}

/** Where files land, and where they are sent on afterwards. */
export default function FilesSection({ settings, onSave }: SectionProps) {
  const [subfolder, setSubfolder] = useState(settings.save.subfolder || "");
  const saver = useSaver();

  return (
    <>
      <Section
        title="Unde se salvează materialele generate"
        description={
          <>
            Fiecare material generat este salvat automat pe <code>~/Desktop</code> (pe computerul tău, nu
            doar în container). Aici poți alege un subfolder în interiorul Desktop-ului — lasă gol pentru
            a salva direct în Desktop.
          </>
        }
      >
        <input
          type="text"
          placeholder="ex: Materiale AI (opțional)"
          value={subfolder}
          onChange={(e) => setSubfolder(e.target.value)}
        />
        <p className="hint">
          Se va salva în: <code>~/Desktop{subfolder.trim() ? `/${subfolder.trim()}` : ""}</code>
        </p>
        <SaveBar
          dirty={subfolder !== (settings.save.subfolder || "")}
          saving={saver.saving}
          status={saver.status}
          onSave={() => saver.run(() => onSave({ save: { subfolder } }), "Locul de salvare a fost actualizat.")}
        />
      </Section>

      {FRONTEND_PLUGINS.map((plugin) => (
        <div key={plugin.id} className="settings-section">
          {plugin.renderSettings()}
        </div>
      ))}

      {Object.values(settings.plugins).map((plugin) => (
        <PluginFields
          key={plugin.id}
          plugin={plugin}
          values={plugin.values}
          onSave={(patch) => onSave({ plugins: { [plugin.id]: patch } })}
        />
      ))}
    </>
  );
}
