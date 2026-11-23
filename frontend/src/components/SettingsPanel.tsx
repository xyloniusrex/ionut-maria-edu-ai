import { useEffect, useState } from "react";

import { fetchSettings, saveSettings } from "../api";
import { connectMicrosoft, disconnectMicrosoft, getMicrosoftAccount } from "../msAuth";

interface Props {
  open: boolean;
  onClose: () => void;
}

export default function SettingsPanel({ open, onClose }: Props) {
  const [hasApiKey, setHasApiKey] = useState(false);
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
  const [msAccount, setMsAccount] = useState<string | null>(null);
  const [msBusy, setMsBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    fetchSettings()
      .then((s) => {
        setHasApiKey(s.has_api_key);
        setCustomPrompt(s.custom_system_prompt || "");
        setSaveSubfolder(s.save_subfolder || "");
        setModelTimeout(s.model_timeout_seconds || 60);
      })
      .catch((err) => setError(err.message));
    getMicrosoftAccount()
      .then((acc) => setMsAccount(acc?.username || null))
      .catch(() => setMsAccount(null));
  }, [open]);

  async function handleConnectMicrosoft() {
    setMsBusy(true);
    setError(null);
    try {
      const account = await connectMicrosoft();
      setMsAccount(account.username);
      setStatus(`✅ Conectat la Microsoft ca ${account.username}.`);
    } catch (err: any) {
      setError(err.message || "Conectarea la Microsoft a eșuat.");
    } finally {
      setMsBusy(false);
    }
  }

  async function handleDisconnectMicrosoft() {
    setMsBusy(true);
    setError(null);
    try {
      await disconnectMicrosoft();
      setMsAccount(null);
      setStatus("Contul Microsoft a fost deconectat.");
    } catch (err: any) {
      setError(err.message || "Deconectarea a eșuat.");
    } finally {
      setMsBusy(false);
    }
  }

  async function handleSaveKey() {
    if (!apiKeyInput.trim()) return;
    setSavingKey(true);
    setError(null);
    try {
      const s = await saveSettings({ api_key: apiKeyInput.trim() });
      setHasApiKey(s.has_api_key);
      setApiKeyInput("");
      setStatus("✅ Cheia API a fost salvată.");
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
      const s = await saveSettings({ clear_api_key: true });
      setHasApiKey(s.has_api_key);
      setStatus("🗑️ Cheia API a fost ștearsă.");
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
      await saveSettings({ custom_system_prompt: customPrompt });
      setStatus("✅ Promptul personalizat a fost salvat.");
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
      await saveSettings({ save_subfolder: saveSubfolder });
      setStatus("✅ Locul de salvare a fost actualizat.");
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
      await saveSettings({ model_timeout_seconds: modelTimeout });
      setStatus("✅ Timeout-ul a fost actualizat.");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSavingTimeout(false);
    }
  }

  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>⚙️ Setări</h2>
          <button className="modal-close" onClick={onClose}>
            ✕
          </button>
        </div>

        {error && <p className="hint-error">⚠️ {error}</p>}
        {status && <p className="hint-ok">{status}</p>}

        <div className="field">
          <label>Cheie API NVIDIA</label>
          <p className="hint">
            {hasApiKey
              ? "O cheie este salvată pe server. Introduce una nouă pentru a o înlocui."
              : "Nicio cheie salvată încă. Ia una gratuită de pe build.nvidia.com."}
          </p>
          <input
            type="password"
            placeholder={hasApiKey ? "•••••••• (cheie salvată)" : "nvapi-..."}
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.target.value)}
          />
          <div className="button-row">
            <button onClick={handleSaveKey} disabled={savingKey || !apiKeyInput.trim()}>
              {savingKey ? "Se salvează..." : "Salvează cheia"}
            </button>
            {hasApiKey && (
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
          <label>Conturi conectate</label>
          <p className="hint">
            Conectează-ți contul Microsoft ca să trimiți prezentările direct în OneDrive, pentru
            a le deschide și edita în PowerPoint Online.
          </p>
          <div className="button-row">
            {msAccount ? (
              <>
                <span className="hint-ok inline-status">✅ Conectat ca {msAccount}</span>
                <button className="button-secondary" onClick={handleDisconnectMicrosoft} disabled={msBusy}>
                  Deconectează Microsoft
                </button>
              </>
            ) : (
              <button onClick={handleConnectMicrosoft} disabled={msBusy}>
                {msBusy ? "Se conectează..." : "🔗 Conectează Microsoft 365"}
              </button>
            )}
          </div>
          <p className="hint">
            Google Slides/Docs — nu e încă configurat (are nevoie de un Client ID OAuth din
            Google Cloud Console).
          </p>
        </div>

        <div className="field">
          <label>Timeout model (secunde)</label>
          <p className="hint">
            Dacă modelul nu mai trimite niciun răspuns (nici măcar „gândire”) timp de atâtea
            secunde, generarea este întreruptă automat. Modelele de raționament pot avea nevoie
            de timp — nu seta o valoare prea mică.
          </p>
          <input
            type="number"
            min={10}
            max={600}
            value={modelTimeout}
            onChange={(e) => setModelTimeout(Number(e.target.value) || 60)}
          />
          <div className="button-row">
            <button onClick={handleSaveTimeout} disabled={savingTimeout}>
              {savingTimeout ? "Se salvează..." : "Salvează timeout-ul"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
