import { useEffect, useState } from "react";

import { fetchModels, ModelInfo } from "../../api";
import { SectionProps } from "./common";
import { Row, SaveBar, Section, Select, useSaver } from "./controls";
import ModelFinder from "./ModelFinder";

/** Everything about reaching the model provider: the key, which model new
 * generations start on, and how long to wait on a silent one. */
export default function ProviderSection({ settings, onSave }: SectionProps) {
  const [apiKey, setApiKey] = useState("");
  const [defaultModel, setDefaultModel] = useState(settings.provider.default_model);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [autoDefault, setAutoDefault] = useState("");
  const key = useSaver();
  const rest = useSaver();

  useEffect(() => {
    fetchModels()
      .then((data) => {
        setModels(data.models);
        setAutoDefault(data.probe.recommended.default);
      })
      .catch(() => setModels([]));
  }, []);

  const modelOptions = [
    {
      value: "",
      label: autoDefault
        ? `Automat — găsit de căutarea de modele (acum: ${autoDefault})`
        : "Automat — implicit din catalog",
    },
    ...models.map((model) => ({
      value: model.id,
      label: model.responsive === false ? `${model.label} — nu răspunde` : model.label,
    })),
  ];

  return (
    <>
      <Section
        title="Cheie API NVIDIA"
        description={
          settings.provider.has_api_key
            ? "O cheie este salvată pe server. Introdu una nouă pentru a o înlocui."
            : "Nicio cheie salvată încă. Ia una gratuită de pe build.nvidia.com."
        }
      >
        <input
          type="password"
          placeholder={settings.provider.has_api_key ? "•••••••• (cheie salvată)" : "nvapi-..."}
          value={apiKey}
          onChange={(e) => setApiKey(e.target.value)}
        />
        <div className="settings-savebar">
          <button
            onClick={() =>
              key.run(async () => {
                await onSave({ provider: { nvidia_api_key: apiKey.trim() } });
                setApiKey("");
              }, "Cheia API a fost salvată.")
            }
            disabled={key.saving || !apiKey.trim()}
          >
            {key.saving ? "Se salvează..." : "Salvează cheia"}
          </button>
          {settings.provider.has_api_key && (
            <button
              className="button-secondary"
              onClick={() => key.run(() => onSave({ provider: { nvidia_api_key: "" } }), "Cheia a fost ștearsă.")}
              disabled={key.saving}
            >
              Șterge cheia
            </button>
          )}
          {key.status && (
            <span className={key.status.isError ? "hint-error" : "hint-ok"}>{key.status.text}</span>
          )}
        </div>
      </Section>

      <Section title="Model">
        <Row
          label="Model implicit"
          hint="Cu ce model pornește selectorul din bara din stânga. Poți oricând alege altul înainte de o generare, iar fiecare agent poate avea propriul model (Setări → Agenți)."
        >
          <Select value={defaultModel} options={modelOptions} onChange={setDefaultModel} />
        </Row>
        <p className="hint">
          Nu există niciun timeout de generare. O generare rulează cât îi trebuie — minute, dacă
          modelul are nevoie de minute — și se oprește doar în trei feluri: modelul termină, modelul
          dă eroare, sau apeși <strong>⏹ Oprește</strong>.
        </p>
        <SaveBar
          dirty={defaultModel !== settings.provider.default_model}
          saving={rest.saving}
          status={rest.status}
          onSave={() => rest.run(() => onSave({ provider: { default_model: defaultModel } }), "Salvat.")}
        />
      </Section>

      <ModelFinder
        defaultModel={settings.provider.default_model}
        onUseAsDefault={async (modelId) => {
          await onSave({ provider: { default_model: modelId } });
          setDefaultModel(modelId);
        }}
      />
    </>
  );
}
