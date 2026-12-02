import { ReactNode } from "react";

import { ArtifactKind, PluginRunResult } from "../api";

export interface FrontendArtifact {
  path: string;
  displayPath: string | null;
  kind: ArtifactKind;
}

/** A plugin that runs entirely in the browser (no backend token involved) —
 * e.g. OneDrive upload, which authenticates via an MSAL popup and talks to
 * Microsoft Graph directly. Shares the same shape as a backend Plugin
 * (id/label/description/accepts + a post-save action) so `ExportActions`
 * can render both kinds of plugin identically. */
export interface FrontendPlugin {
  id: string;
  label: string;
  description: string;
  accepts: ArtifactKind[];
  afterSave(artifact: FrontendArtifact): Promise<PluginRunResult>;
  /** "Settings" for this kind of plugin isn't a text field — it's a
   * connect/disconnect flow — so it gets to render its own UI instead of
   * being forced through a declarative settings_schema. */
  renderSettings(): ReactNode;
}
