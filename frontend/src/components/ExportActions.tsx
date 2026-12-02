import { useEffect, useState } from "react";

import { ArtifactKind, downloadUrl, fetchPlugins, HarnessApiError, PluginInfo, runPlugin } from "../api";
import ErrorBlock from "./ErrorBlock";
import { FRONTEND_PLUGINS } from "../plugins/registry";
import { FrontendPlugin } from "../plugins/types";

interface Artifact {
  path: string | null;
  displayPath: string | null;
  kind: ArtifactKind;
}

interface Props {
  artifact: Artifact;
  status: string | null;
}

interface RunState {
  busy: boolean;
  ok: boolean | null;
  url: string | null;
  code?: string;
  detail?: string;
}

export default function ExportActions({ artifact, status }: Props) {
  const [backendPlugins, setBackendPlugins] = useState<PluginInfo[]>([]);
  const [runStates, setRunStates] = useState<Record<string, RunState>>({});

  useEffect(() => {
    fetchPlugins()
      .then(setBackendPlugins)
      .catch(() => setBackendPlugins([]));
  }, []);

  if (!artifact.displayPath && !status) return null;

  const applicableBackend = backendPlugins.filter((p) => p.configured && p.accepts.includes(artifact.kind));
  const applicableFrontend = FRONTEND_PLUGINS.filter((p) => p.accepts.includes(artifact.kind));

  function setRunning(pluginId: string) {
    setRunStates((s) => ({ ...s, [pluginId]: { busy: true, ok: null, url: null } }));
  }

  function setResult(pluginId: string, ok: boolean, url: string | null, code?: string, detail?: string) {
    setRunStates((s) => ({ ...s, [pluginId]: { busy: false, ok, url, code, detail } }));
  }

  async function runBackendPlugin(plugin: PluginInfo) {
    if (!artifact.path) return;
    setRunning(plugin.id);
    try {
      const res = await runPlugin(plugin.id, artifact.path);
      setResult(plugin.id, res.ok, res.url, res.code || undefined, res.detail || undefined);
    } catch (err: any) {
      const info = err instanceof HarnessApiError ? err.info : { code: undefined, what: err.message };
      setResult(plugin.id, false, null, info.code, info.what);
    }
  }

  async function runFrontendPlugin(plugin: FrontendPlugin) {
    if (!artifact.path) return;
    setRunning(plugin.id);
    try {
      const res = await plugin.afterSave({ path: artifact.path, displayPath: artifact.displayPath, kind: artifact.kind });
      setResult(plugin.id, res.ok, res.url, res.code || undefined, res.detail || undefined);
    } catch (err: any) {
      setResult(plugin.id, false, null, undefined, err.message);
    }
  }

  const allApplicable: { id: string; label: string; onRun: () => void }[] = [
    ...applicableBackend.map((p) => ({ id: p.id, label: p.label, onRun: () => runBackendPlugin(p) })),
    ...applicableFrontend.map((p) => ({ id: p.id, label: p.label, onRun: () => runFrontendPlugin(p) })),
  ];

  return (
    <div className="saved-badge">
      {artifact.displayPath && (
        <span>
          Salvat în <code>{artifact.displayPath}</code>
        </span>
      )}
      {artifact.path && (
        <a className="saved-download" href={downloadUrl(artifact.path)} target="_blank" rel="noreferrer">
          Descarcă fișierul
        </a>
      )}
      {artifact.path &&
        allApplicable.map((plugin) => {
          const state = runStates[plugin.id];
          return (
            <button
              key={plugin.id}
              className="button-secondary button-small"
              onClick={plugin.onRun}
              disabled={state?.busy}
            >
              {state?.busy ? "Se trimite..." : `Trimite pe ${plugin.label}`}
            </button>
          );
        })}
      {status && <span className="saved-status">{status}</span>}
      {allApplicable.map((plugin) => {
        const state = runStates[plugin.id];
        if (state === undefined || state.ok === null) return null;
        if (state.ok) {
          return (
            <span key={plugin.id} className="saved-status">
              Trimis prin {plugin.label}.{" "}
              {state.url && (
                <a href={state.url} target="_blank" rel="noreferrer">
                  Deschide →
                </a>
              )}
            </span>
          );
        }
        return (
          <ErrorBlock
            key={plugin.id}
            error={{ code: state.code, what: state.detail || `Trimiterea prin ${plugin.label} a eșuat.` }}
            label={`${plugin.label} — trimitere eșuată`}
          />
        );
      })}
    </div>
  );
}
