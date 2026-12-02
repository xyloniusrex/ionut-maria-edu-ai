import { useEffect, useState } from "react";

import { downloadUrl, PluginRunResult } from "../api";
import { connectMicrosoft, disconnectMicrosoft, getMicrosoftAccount, uploadToOneDrive } from "../msAuth";
import { FrontendArtifact, FrontendPlugin } from "./types";

async function afterSave(artifact: FrontendArtifact): Promise<PluginRunResult> {
  let account = await getMicrosoftAccount();
  if (!account) {
    account = await connectMicrosoft();
  }
  const fileRes = await fetch(downloadUrl(artifact.path));
  if (!fileRes.ok) throw new Error("Nu am putut citi fișierul .pptx salvat.");
  const blob = await fileRes.blob();
  const filename = artifact.path.split("/").pop() || "prezentare.pptx";
  const result = await uploadToOneDrive(filename, blob);
  return { label: "OneDrive", ok: true, url: result.webUrl, detail: null };
}

function OneDriveSettings() {
  const [msAccount, setMsAccount] = useState<string | null>(null);
  const [msBusy, setMsBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getMicrosoftAccount()
      .then((acc) => setMsAccount(acc?.username || null))
      .catch(() => setMsAccount(null));
  }, []);

  async function handleConnect() {
    setMsBusy(true);
    setError(null);
    try {
      const account = await connectMicrosoft();
      setMsAccount(account.username);
    } catch (err: any) {
      setError(err.message || "Conectarea la Microsoft a eșuat.");
    } finally {
      setMsBusy(false);
    }
  }

  async function handleDisconnect() {
    setMsBusy(true);
    setError(null);
    try {
      await disconnectMicrosoft();
      setMsAccount(null);
    } catch (err: any) {
      setError(err.message || "Deconectarea a eșuat.");
    } finally {
      setMsBusy(false);
    }
  }

  return (
    <div className="field">
      <label>OneDrive / PowerPoint Online</label>
      <p className="hint">
        Conectează-ți contul Microsoft ca să trimiți prezentările direct în OneDrive, pentru a le
        deschide și edita în PowerPoint Online.
      </p>
      {error && <p className="hint-error">{error}</p>}
      <div className="button-row">
        {msAccount ? (
          <>
            <span className="hint-ok inline-status">Conectat ca {msAccount}</span>
            <button className="button-secondary" onClick={handleDisconnect} disabled={msBusy}>
              Deconectează Microsoft
            </button>
          </>
        ) : (
          <button onClick={handleConnect} disabled={msBusy}>
            {msBusy ? "Se conectează..." : "Conectează Microsoft 365"}
          </button>
        )}
      </div>
    </div>
  );
}

export const onedrivePlugin: FrontendPlugin = {
  id: "onedrive",
  label: "OneDrive",
  description: "Trimite prezentarea generată direct în OneDrive, ca s-o deschizi în PowerPoint Online.",
  accepts: ["presentation"],
  afterSave,
  renderSettings: () => <OneDriveSettings />,
};
