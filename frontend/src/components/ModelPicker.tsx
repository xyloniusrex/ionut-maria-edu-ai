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
          onChange(res.models[0].id);
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  return (
    <div className="field">
      <label>Model NVIDIA</label>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {models.map((m) => (
          <option key={m.id} value={m.id}>
            {m.label}
          </option>
        ))}
      </select>
      {error && <p className="hint hint-error">Nu am putut lua lista de modele: {error}</p>}
    </div>
  );
}
