import { useEffect, useState } from "react";

import { AgentRole, AgentRoleOverrides, fetchModels, ModelInfo, PipelineSettings } from "../../api";
import { SectionProps, STAGE_LABELS } from "./common";
import {
  ChipPicker,
  NumberBox,
  Row,
  SaveBar,
  Section,
  Select,
  Toggle,
  useDraft,
  useSaver,
} from "./controls";

/** The agent panel: the pipeline's limits, and every individual model call
 * the harness makes.
 *
 * Each row is a real call with a real cost, which is why the description
 * says what the call *does* rather than naming a knob: turning off
 * "verificare" per slide is a decision about whether a wrong sum gets
 * caught, and turning off the pipeline entirely is a decision about
 * quality versus the ~10x fewer requests of the single-call path.
 */

function RoleRow({
  role,
  stored,
  modelOptions,
  onSave,
  onReset,
}: {
  role: AgentRole;
  stored: AgentRoleOverrides;
  modelOptions: { value: string; label: string }[];
  onSave: (patch: AgentRoleOverrides) => Promise<void>;
  onReset: () => Promise<void>;
}) {
  const initial: Required<AgentRoleOverrides> = {
    enabled: stored.enabled ?? role.defaults.enabled,
    model: stored.model ?? role.defaults.model,
    temperature: stored.temperature ?? role.defaults.temperature,
    max_tokens: stored.max_tokens ?? role.defaults.max_tokens,
  };
  const draft = useDraft(initial);
  const saver = useSaver(() => draft.reset());
  const config = draft.draft;
  const customized = Object.keys(stored).length > 0;

  return (
    <div className={config.enabled ? "agent-role" : "agent-role agent-role-off"}>
      <div className="agent-role-head">
        <Toggle
          label={role.label}
          checked={config.enabled}
          disabled={role.required}
          onChange={(value) => draft.set("enabled", value)}
        />
        <span className="agent-role-tags">
          {role.required && <span className="tag">obligatoriu</span>}
          {customized && <span className="tag tag-on">modificat</span>}
          {role.skills.map((skill) => (
            <span key={skill} className="tag tag-dim">
              {skill}
            </span>
          ))}
        </span>
      </div>
      <p className="hint">{role.description}</p>
      <div className="agent-role-controls">
        <label>
          <span className="hint">Model</span>
          <Select value={config.model} options={modelOptions} onChange={(value) => draft.set("model", value)} />
        </label>
        <label>
          <span className="hint">Temperatură</span>
          <NumberBox
            value={config.temperature}
            min={0}
            max={2}
            step={0.1}
            onChange={(value) => draft.set("temperature", value)}
          />
        </label>
        <label>
          <span className="hint">Tokeni maxim</span>
          <NumberBox
            value={config.max_tokens}
            min={128}
            max={16384}
            step={256}
            onChange={(value) => draft.set("max_tokens", value)}
          />
        </label>
      </div>
      <SaveBar
        dirty={draft.dirty}
        saving={saver.saving}
        status={saver.status}
        saveLabel="Salvează agentul"
        resetLabel="Implicit"
        onSave={() => saver.run(() => onSave(config), "Salvat.")}
        onReset={() => saver.run(onReset, "Revenit la implicit.")}
      />
    </div>
  );
}

export default function AgentsSection({ settings, onSave, onReset }: SectionProps) {
  const manifest = settings.agents;
  const pipeline = useDraft<PipelineSettings>(manifest.pipeline);
  const saver = useSaver(() => pipeline.reset());
  const [models, setModels] = useState<ModelInfo[]>([]);

  useEffect(() => {
    fetchModels()
      .then((data) => setModels(data.models))
      .catch(() => setModels([]));
  }, []);

  const modelOptions = [
    ...manifest.model_choices,
    ...models
      .filter((m) => !manifest.model_choices.some((c) => c.value === m.id))
      .map((m) => ({ value: m.id, label: m.label })),
  ];

  const stages: AgentRole["stage"][] = ["plan", "write", "visual", "review"];
  const config = pipeline.draft;

  return (
    <>
      <Section
        title="Cum lucrează agenții"
        description="Pornit, fiecare material e împărțit în unități (un slide, o secțiune, o întrebare) și fiecare unitate primește agentul ei, cu subagenți pentru text, notiță, diagramă și verificare. Oprit, fiecare material se face dintr-un singur apel: de câteva ori mai rapid și mai ieftin, dar vizibil mai sărac — și nimic nu recitește calculele."
      >
        <Toggle
          label="Agenți per slide / secțiune / întrebare"
          checked={config.pipeline}
          onChange={(value) => pipeline.set("pipeline", value)}
        />
        <Row
          label="Apeluri în paralel"
          hint="Câți subagenți rulează simultan. Mai mult = mai rapid, dar NVIDIA limitează numărul de cereri pe minut (~40 pe planul gratuit)."
        >
          <NumberBox
            value={config.max_parallel}
            min={1}
            max={8}
            onChange={(value) => pipeline.set("max_parallel", value)}
          />
        </Row>
        <Row label="Reîncercări per apel" hint="Câte încercări în plus are un subagent care eșuează.">
          <NumberBox value={config.retries} min={0} max={3} onChange={(value) => pipeline.set("retries", value)} />
        </Row>
        <Toggle
          label="Model de rezervă după reîncercări"
          hint="Unele modele „gândesc” până își consumă tot bugetul și răspund gol — la fel, de fiecare dată. Pornit, ultima încercare a unui subagent se face pe Nemotron 3 Ultra (măsurat ca fiind de încredere pentru apeluri scurte), iar un pas care a eșuat de două ori la rând pornește direct cu el pentru următoarele 3 minute."
          checked={config.fallback_model}
          onChange={(value) => pipeline.set("fallback_model", value)}
        />
        <Row label="Timeout per subagent" hint="Un apel scurt care nu a răspuns atât timp e blocat, nu lent.">
          <NumberBox
            value={config.call_timeout_seconds}
            min={20}
            max={300}
            onChange={(value) => pipeline.set("call_timeout_seconds", value)}
            suffix="secunde"
          />
        </Row>
        <Row
          label="Liniște maximă după plan"
          hint="Cât timp au voie agenții să nu raporteze NIMIC înainte să fie considerați blocați. Nu e un timp total: cronometrul se resetează la fiecare pas raportat, deci o prezentare cu treizeci de pași rulează cât îi trebuie. Nu poate coborî sub „Timeout per subagent” plus un minut — cea mai lungă liniște normală e exact un apel lent."
        >
          <NumberBox
            value={config.post_process_timeout_seconds}
            min={60}
            max={900}
            onChange={(value) => pipeline.set("post_process_timeout_seconds", value)}
            suffix="secunde"
          />
        </Row>
        <Row
          label="Materiale fără agenți"
          hint="Tipurile de material care rămân pe calea cu un singur apel, chiar cu agenții porniți."
          wide
        >
          <ChipPicker
            options={settings.skills.map((skill) => ({
              value: skill.id,
              label: `${skill.emoji} ${skill.label}`,
            }))}
            selected={config.skills_off}
            onChange={(values) => pipeline.set("skills_off", values)}
            emptyLabel="toate folosesc agenți"
          />
        </Row>
        <SaveBar
          dirty={pipeline.dirty}
          saving={saver.saving}
          status={saver.status}
          onSave={() => saver.run(() => onSave({ agents: { pipeline: config } }), "Salvat.")}
          onReset={() => saver.run(() => onReset("agents"), "Agenții au revenit la valorile implicite.")}
        />
      </Section>

      {stages.map((stage) => {
        const roles = manifest.roles.filter((role) => role.stage === stage);
        if (roles.length === 0) return null;
        return (
          <Section key={stage} title={STAGE_LABELS[stage] || stage}>
            {roles.map((role) => (
              <RoleRow
                key={role.id}
                role={role}
                stored={manifest.stored[role.id] || {}}
                modelOptions={modelOptions}
                onSave={(patch) => onSave({ agents: { roles: { [role.id]: patch } } })}
                onReset={() => onReset("agent_role", role.id)}
              />
            ))}
          </Section>
        );
      })}
    </>
  );
}
