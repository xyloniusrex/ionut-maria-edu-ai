import { useEffect, useState } from "react";

import { fetchModels, ModelInfo } from "../../api";
import { SectionProps } from "./common";
import { NumberBox, Row, SaveBar, Section, Select, useSaver } from "./controls";

/** Everything about reaching the model provider: the key, which model new
 * generations start on, and how long to wait on a silent one. */
export default function ProviderSection({ settings, onSave }: SectionProps) {
  const [apiKey, setApiKey] = useState("");
  const [timeout, setTimeoutValue] = useState(settings.provider.model_timeout_seconds);
  const [defaultModel, setDefaultModel] = useState(settings.provider.default_model);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const key = useSaver();
  const rest = useSaver();

  useEffect(() => {
    fetchModels()
      .then((data) => setModels(data.models))
      .catch(() => setModels([]));
  }, []);

  const modelOptions = [
    { value: "", label: "Implicit din catalog (primul model responsiv)" },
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

      <Section title="Model și timeout">
        <Row
          label="Model implicit"
          hint="Cu ce model pornește selectorul din bara din stânga. Poți oricând alege altul înainte de o generare, iar fiecare agent poate avea propriul model (Setări → Agenți)."
        >
          <Select value={defaultModel} options={modelOptions} onChange={setDefaultModel} />
        </Row>
        <Row
          label="Timeout la amuțire"
          hint="Cât timp are voie modelul să nu trimită NIMIC (nici măcar „gândire”) în mijlocul unui răspuns, înainte ca generarea să fie oprită (E_IDLE_TIMEOUT). Nu limitează durata totală: orice semn de viață resetează cronometrul. Nici așteptarea până la primul token nu intră aici — aceea are propria limită, de câteva minute, pentru că un model care „gândește” poate sta mult înainte să scrie prima literă. Minimul e 45s (sub atât, pauzele normale ale unui model de raționament arată ca o blocare); 60s e recomandat."
        >
          <NumberBox value={timeout} min={45} max={600} onChange={setTimeoutValue} suffix="secunde" />
        </Row>
        <SaveBar
          dirty={
            timeout !== settings.provider.model_timeout_seconds ||
            defaultModel !== settings.provider.default_model
          }
          saving={rest.saving}
          status={rest.status}
          onSave={() =>
            rest.run(
              () => onSave({ provider: { model_timeout_seconds: timeout, default_model: defaultModel } }),
              "Salvat."
            )
          }
        />
      </Section>
    </>
  );
}
