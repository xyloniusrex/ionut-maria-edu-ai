import { useEffect, useState } from "react";

import { fetchModels, ModelInfo } from "../api";

interface Props {
  value: string;
  onChange: (modelId: string) => void;
}

export default function ModelPicker({ value, onChange }: Props) {
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchModels()
      .then((res) => {
        setModels(res.models);
        if (!value && res.models.length > 0) {
          // The server's `default` is the teacher's saved default model
          // (Setări → Model), else the model finder's pick. This used to
          // take the first list entry, so the saved default was ignored.
          // Never auto-select a model known not to answer: it would hang
          // with no timeout and look like NVIDIA being unreachable.
          const preferred = res.models.find((m) => m.id === res.default && m.responsive !== false);
          const firstUsable = preferred || res.models.find((m) => m.responsive !== false) || res.models[0];
          onChange(firstUsable.id);
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  const selected = models.find((m) => m.id === value);

  return (
    <div className="field">
      <label>Model NVIDIA</label>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {models.map((m) => (
          <option key={m.id} value={m.id}>
            {m.label}
            {m.responsive === false ? " (nu răspunde)" : ""}
          </option>
        ))}
      </select>
      {selected?.probe && selected.probe.verdict !== "works" && selected.responsive !== false && (
        <p className="hint hint-error">
          La căutarea automată de modele, acesta a ieșit „{selected.probe.verdict_label || selected.probe.verdict}”
          {selected.probe.detail ? `: ${selected.probe.detail}` : ""}. Vezi Setări → Model și conexiune.
        </p>
      )}
      {selected?.responsive === false && (
        <p className="hint hint-error">
          La ultima verificare, acest model nu a răspuns deloc. Pentru că nu există niciun timeout de
          generare, cu el generarea va aștepta la infinit, până apeși „⏹ Oprește”. Alege un model
          fără „(nu răspunde)”.
        </p>
      )}
      {error && <p className="hint hint-error">Nu am putut lua lista de modele: {error}</p>}
    </div>
  );
}
