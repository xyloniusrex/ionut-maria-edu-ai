import { useState } from "react";

import { StyleGroup } from "../../api";
import { SectionProps } from "./common";
import { Row, SaveBar, Section, Select, useSaver } from "./controls";

/** The teacher-facing style layer: the free-text prompt added to every
 * request, and what the three sidebar pickers come preselected with.
 * Neither can reach the safety/pedagogy base prompt — see the comment at
 * the foot of backend/app/services/prompts.py. */
export default function PedagogySection({ settings, onSave }: SectionProps) {
  const [prompt, setPrompt] = useState(settings.pedagogy.custom_system_prompt || "");
  const [defaults, setDefaults] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      settings.style_groups.map((g) => [`default_${g.key}`, settings.pedagogy[`default_${g.key}`] || g.default])
    )
  );
  const promptSaver = useSaver();
  const defaultsSaver = useSaver();

  const storedDefaults = Object.fromEntries(
    settings.style_groups.map((g) => [`default_${g.key}`, settings.pedagogy[`default_${g.key}`] || g.default])
  );

  return (
    <>
      <Section
        title="Prompt personalizat (stil)"
        description="Instrucțiuni suplimentare trimise modelului la fiecare generare — de exemplu „folosește emoji și propoziții foarte scurte” sau „scrie în rime”. Se adaugă peste regulile de bază (limbă, vârstă, siguranță), nu le înlocuiesc."
      >
        <textarea
          rows={5}
          placeholder="Ex: Scrie într-un ton jucăuș, cu multe emoji, și pune accent pe exemple cu animale."
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
        />
        <SaveBar
          dirty={prompt !== (settings.pedagogy.custom_system_prompt || "")}
          saving={promptSaver.saving}
          status={promptSaver.status}
          onSave={() =>
            promptSaver.run(() => onSave({ pedagogy: { custom_system_prompt: prompt } }), "Promptul a fost salvat.")
          }
        />
      </Section>

      {settings.style_groups.length > 0 && (
        <Section
          title="Ton, lungime și detaliu — valori implicite"
          description="Cu ce vin preselectate cele trei opțiuni din bara din stânga. Poți alege altceva pentru un singur material fără să schimbi valorile de aici, iar o materie poate avea propriile valori (Setări → Materii)."
        >
          {settings.style_groups.map((group: StyleGroup) => (
            <Row key={group.key} label={group.label} hint={group.hint}>
              <Select
                value={defaults[`default_${group.key}`] || group.default}
                options={group.choices}
                onChange={(value) => setDefaults((v) => ({ ...v, [`default_${group.key}`]: value }))}
              />
            </Row>
          ))}
          <SaveBar
            dirty={JSON.stringify(defaults) !== JSON.stringify(storedDefaults)}
            saving={defaultsSaver.saving}
            status={defaultsSaver.status}
            onSave={() => defaultsSaver.run(() => onSave({ pedagogy: defaults }), "Valorile implicite au fost salvate.")}
          />
        </Section>
      )}
    </>
  );
}
