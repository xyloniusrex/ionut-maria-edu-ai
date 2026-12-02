import { useEffect, useState } from "react";

import { fetchSettings, PluginInfo, PluginSettingsValues, saveSettings, SettingsInfo } from "../api";
import { FRONTEND_PLUGINS } from "../plugins/registry";

interface Props {
  open: boolean;
  onClose: () => void;
}

/** Renders one backend plugin's settings fields straight from its declared
 * `settings_schema` — adding a 2nd/3rd backend plugin needs zero changes
 * here, only a new module under `app/plugins/`. */
function PluginSettingsFields({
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
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<{ text: string; isError: boolean } | null>(null);

  function hasStoredValue(key: string): boolean {
    const v = values[key];
    return typeof v === "object" && v !== null && v.has_value;
  }

  async function handleSave() {
    setSaving(true);
    setStatus(null);
    const patch: Record<string, string> = {};
    for (const field of plugin.settings_schema) {
      // Password fields: only send if the teacher typed a new value — an
      // empty input means "leave the stored secret alone", not "clear it"
      // (clearing has its own explicit button below).
      if (field.kind === "password") {
        if (inputs[field.key]) patch[field.key] = inputs[field.key];
      } else {
        patch[field.key] = inputs[field.key];
      }
    }
    try {
      await onSave(patch);
      setInputs((prev) => {
        const next = { ...prev };
        for (const field of plugin.settings_schema) if (field.kind === "password") next[field.key] = "";
        return next;
      });
      setStatus({ text: `${plugin.label} salvat.`, isError: false });
    } catch (err: any) {
      setStatus({ text: err.message, isError: true });
    } finally {
      setSaving(false);
    }
  }

  async function handleClear(key: string) {
    setSaving(true);
    setStatus(null);
    try {
      await onSave({ [key]: "" });
      setStatus({ text: "Șters.", isError: false });
    } catch (err: any) {
      setStatus({ text: err.message, isError: true });
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="field">
      <label>{plugin.label}</label>
      <p className="hint">{plugin.description}</p>
      {status && <p className={status.isError ? "hint-error" : "hint-ok"}>{status.text}</p>}
      {plugin.settings_schema.map((field) => (
        <div key={field.key} className="button-row">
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
              onClick={() => handleClear(field.key)}
              disabled={saving}
            >
              Șterge
            </button>
          )}
        </div>
      ))}
      <div className="button-row">
        <button onClick={handleSave} disabled={saving}>
          {saving ? "Se salvează..." : `Salvează ${plugin.label}`}
        </button>
        {plugin.configured && <span className="hint-ok inline-status">Configurat</span>}
      </div>
    </div>
  );
}

export default function SettingsPanel({ open, onClose }: Props) {
  const [settings, setSettings] = useState<SettingsInfo | null>(null);
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [customPrompt, setCustomPrompt] = useState("");
  const [saveSubfolder, setSaveSubfolder] = useState("");
  const [modelTimeout, setModelTimeout] = useState(60);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [savingKey, setSavingKey] = useState(false);
  const [savingPrompt, setSavingPrompt] = useState(false);
  const [savingFolder, setSavingFolder] = useState(false);
  const [savingTimeout, setSavingTimeout] = useState(false);

  useEffect(() => {
    if (!open) return;
    fetchSettings()
      .then((s) => {
        setSettings(s);
        setCustomPrompt(s.pedagogy.custom_system_prompt || "");
        setSaveSubfolder(s.save.subfolder || "");
        setModelTimeout(s.provider.model_timeout_seconds || 60);
      })
      .catch((err) => setError(err.message));
  }, [open]);

  async function handleSaveKey() {
    if (!apiKeyInput.trim()) return;
    setSavingKey(true);
    setError(null);
    try {
      const s = await saveSettings({ provider: { nvidia_api_key: apiKeyInput.trim() } });
      setSettings(s);
      setApiKeyInput("");
      setStatus("Cheia API a fost salvată.");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSavingKey(false);
    }
  }

  async function handleClearKey() {
    setSavingKey(true);
    setError(null);
    try {
      const s = await saveSettings({ provider: { nvidia_api_key: "" } });
      setSettings(s);
      setStatus("Cheia API a fost ștearsă.");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSavingKey(false);
    }
  }

  async function handleSavePrompt() {
    setSavingPrompt(true);
    setError(null);
    try {
      const s = await saveSettings({ pedagogy: { custom_system_prompt: customPrompt } });
      setSettings(s);
      setStatus("Promptul personalizat a fost salvat.");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSavingPrompt(false);
    }
  }

  async function handleSaveFolder() {
    setSavingFolder(true);
    setError(null);
    try {
      const s = await saveSettings({ save: { subfolder: saveSubfolder } });
      setSettings(s);
      setStatus("Locul de salvare a fost actualizat.");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSavingFolder(false);
    }
  }

  async function handleSaveTimeout() {
    setSavingTimeout(true);
    setError(null);
    try {
      const s = await saveSettings({ provider: { model_timeout_seconds: modelTimeout } });
      setSettings(s);
      setStatus("Timeout-ul a fost actualizat.");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSavingTimeout(false);
    }
  }

  async function handleSavePlugin(pluginId: string, patch: Record<string, string>) {
    const s = await saveSettings({ plugins: { [pluginId]: patch } });
    setSettings(s);
  }

  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>Setări</h2>
          <button className="modal-close" onClick={onClose}>
            ✕
          </button>
        </div>

        {error && <p className="hint-error">{error}</p>}
        {status && <p className="hint-ok">{status}</p>}

        <div className="field">
          <label>Cheie API NVIDIA</label>
          <p className="hint">
            {settings?.provider.has_api_key
              ? "O cheie este salvată pe server. Introduce una nouă pentru a o înlocui."
              : "Nicio cheie salvată încă. Ia una gratuită de pe build.nvidia.com."}
          </p>
          <input
            type="password"
            placeholder={settings?.provider.has_api_key ? "•••••••• (cheie salvată)" : "nvapi-..."}
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.target.value)}
          />
          <div className="button-row">
            <button onClick={handleSaveKey} disabled={savingKey || !apiKeyInput.trim()}>
              {savingKey ? "Se salvează..." : "Salvează cheia"}
            </button>
            {settings?.provider.has_api_key && (
              <button className="button-secondary" onClick={handleClearKey} disabled={savingKey}>
                Șterge cheia
              </button>
            )}
          </div>
        </div>

        <div className="field">
          <label>Prompt personalizat (stil)</label>
          <p className="hint">
            Instrucțiuni suplimentare de stil, trimise modelului la fiecare generare — de
            exemplu "folosește emoji și propoziții foarte scurte" sau "scrie în rime". Nu pot
            anula regulile de siguranță de bază.
          </p>
          <textarea
            rows={4}
            placeholder="Ex: Scrie într-un ton jucăuș, cu multe emoji, și pune accent pe exemple cu animale."
            value={customPrompt}
            onChange={(e) => setCustomPrompt(e.target.value)}
          />
          <div className="button-row">
            <button onClick={handleSavePrompt} disabled={savingPrompt}>
              {savingPrompt ? "Se salvează..." : "Salvează promptul"}
            </button>
          </div>
        </div>

        <div className="field">
          <label>Unde se salvează materialele generate</label>
          <p className="hint">
            Fiecare material generat este salvat automat pe <code>~/Desktop</code> (pe
            computerul tău, nu doar în container). Aici poți alege un subfolder în interiorul
            Desktop-ului — lasă gol pentru a salva direct în Desktop.
          </p>
          <input
            type="text"
            placeholder="ex: Materiale AI (opțional)"
            value={saveSubfolder}
            onChange={(e) => setSaveSubfolder(e.target.value)}
          />
          <p className="hint">
            Se va salva în: <code>~/Desktop{saveSubfolder.trim() ? `/${saveSubfolder.trim()}` : ""}</code>
          </p>
          <div className="button-row">
            <button onClick={handleSaveFolder} disabled={savingFolder}>
              {savingFolder ? "Se salvează..." : "Salvează locul de salvare"}
            </button>
          </div>
        </div>

        <div className="field">
          <label>Timeout model (secunde)</label>
          <p className="hint">
            Dacă modelul nu mai trimite niciun răspuns (nici măcar „gândire”) timp de atâtea
            secunde, generarea este întreruptă automat (E_IDLE_TIMEOUT) — chiar dacă cheia API e
            perfect validă. Modelele de raționament pot avea nevoie de timp; minimul permis e 20s,
            dar 60s e recomandat ca să nu confunzi un model lent cu o cheie greșită.
          </p>
          <input
            type="number"
            min={20}
            max={600}
            value={modelTimeout}
            onChange={(e) => setModelTimeout(Math.max(20, Number(e.target.value) || 60))}
          />
          <div className="button-row">
            <button onClick={handleSaveTimeout} disabled={savingTimeout}>
              {savingTimeout ? "Se salvează..." : "Salvează timeout-ul"}
            </button>
          </div>
        </div>

        {FRONTEND_PLUGINS.map((plugin) => (
          <div key={plugin.id}>{plugin.renderSettings()}</div>
        ))}

        {settings &&
          Object.values(settings.plugins).map((plugin) => (
            <PluginSettingsFields
              key={plugin.id}
              plugin={plugin}
              values={plugin.values}
              onSave={(patch) => handleSavePlugin(plugin.id, patch)}
            />
          ))}
      </div>
    </div>
  );
}
