export const API_BASE =
  (import.meta as any).env?.VITE_BACKEND_URL || "http://localhost:8000";

export interface ModelInfo {
  id: string;
  label: string;
  good_for: string[];
  supports_tools?: boolean;
  // False = the model answered nothing at all in the backend's last probe
  // (see backend/app/services/catalog.py). Such a model hangs rather than
  // erroring, so the picker has to say so up front.
  responsive?: boolean;
}

// Was a closed 5-literal union — now server-driven via fetchSkills() so a
// new skill needs no frontend type change. Validated server-side.
export type ContentType = string;

// The stable, closed taxonomy: which of the 4 editors a skill's result
// mounts into. Unlike ContentType this does NOT grow per skill — multiple
// skills can share a kind (e.g. a future "fișă de lucru" skill would also
// be "text").
export type ArtifactKind = "text" | "quiz" | "presentation" | "animation";

export interface SkillInfo {
  id: string;
  label: string;
  emoji: string;
  description: string;
  kind: ArtifactKind;
  grades: number[] | null;
}

export interface SettingsFieldSchema {
  key: string;
  label: string;
  kind: "text" | "password" | "textarea";
  placeholder: string;
  help: string;
}

export interface PluginInfo {
  id: string;
  label: string;
  description: string;
  accepts: ArtifactKind[];
  configured: boolean;
  settings_schema: SettingsFieldSchema[];
}

export interface PluginRunResult {
  label: string;
  ok: boolean;
  url: string | null;
  detail: string | null;
  code?: string | null;
}

// The structured shape every harness failure now carries: a stable code
// plus three Romanian strings (what/why/how). See backend/app/errors.py.
export interface HarnessErrorInfo {
  code: string;
  what: string;
  why: string;
  how: string;
  detail?: string;
}

function isHarnessErrorInfo(x: any): x is HarnessErrorInfo {
  return x && typeof x === "object" && typeof x.code === "string" && typeof x.what === "string";
}

/** Thrown by handleJson whenever the server's error detail is the
 * structured {code,what,why,how} shape — `.message` is still `what`, so
 * existing `err.message` call sites degrade gracefully, but callers that
 * want the full picture (ExportActions, PreviewPane, SettingsPanel) check
 * `err instanceof HarnessApiError` and read `.info`. */
export class HarnessApiError extends Error {
  info: HarnessErrorInfo;
  constructor(info: HarnessErrorInfo) {
    super(info.what);
    this.info = info;
  }
}

async function _errorDetail(res: Response): Promise<any> {
  let detail: any = res.statusText;
  try {
    const body = await res.json();
    detail = body.detail ?? detail;
  } catch {
    // ignore — no JSON body
  }
  return detail;
}

function _throwForDetail(detail: any): never {
  if (isHarnessErrorInfo(detail)) throw new HarnessApiError(detail);
  if (Array.isArray(detail)) throw new Error(JSON.stringify(detail));
  throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
}

export interface GenerateRequest {
  model: string;
  grade: number;
  subject: string;
  topic: string;
  content_type: ContentType;
}

export interface QuizQuestion {
  question: string;
  options: string[];
  correct_index: number;
  explanation?: string;
}

export interface Quiz {
  title: string;
  questions: QuizQuestion[];
}

export interface Slide {
  heading: string;
  bullets: string[];
  notes?: string;
}

export interface Outline {
  title: string;
  subtitle?: string;
  slides: Slide[];
}

// Hex colors picked from the topic's own text (see
// backend/app/services/pptx_theme.py's theme_colors_dict) — lets the
// frontend's visual slide editor match the deck's actual look without
// reimplementing the keyword-matching logic that picks it.
export interface PresentationTheme {
  primary: string;
  accent: string;
  dark: string;
  motif: string;
  label: string;
}

export interface Illustration {
  title: string;
  data_uri: string;
}

// A plugin's own settings values, masked: a "password" field never echoes
// its raw value, only whether one is stored.
export type PluginSettingsValues = Record<string, string | { has_value: boolean }>;

export interface SettingsInfo {
  provider: { has_api_key: boolean; model_timeout_seconds: number };
  pedagogy: { custom_system_prompt: string };
  save: { subfolder: string };
  plugins: Record<string, PluginInfo & { values: PluginSettingsValues }>;
}

export interface SettingsUpdate {
  provider?: { nvidia_api_key?: string; model_timeout_seconds?: number };
  pedagogy?: { custom_system_prompt?: string };
  save?: { subfolder?: string };
  plugins?: Record<string, Record<string, string>>;
}

export type GenerateResult =
  | { kind: "text"; text: string; illustration?: Illustration | null }
  | { kind: "quiz"; quiz: Quiz }
  | { kind: "animation"; source: string; gif_data_uri: string }
  | { kind: "presentation"; outline: Outline; diagrams?: (string | null)[]; theme?: PresentationTheme };

export type StreamEvent =
  | { phase: "connecting" }
  | { phase: "generating" }
  | { phase: "thinking"; text: string }
  | { phase: "delta"; text: string }
  | { phase: "processing" }
  | ({ phase: "save_error" } & HarnessErrorInfo)
  | ({ phase: "plugin_result"; plugin_id: string } & PluginRunResult)
  | { phase: "done"; result: GenerateResult; saved_path: string | null; display_path: string | null }
  | ({ phase: "error" } & HarnessErrorInfo);

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    _throwForDetail(await _errorDetail(res));
  }
  return res.json();
}

export async function fetchModels(): Promise<{ models: ModelInfo[]; live_available: string[] | null }> {
  const res = await fetch(`${API_BASE}/api/models`);
  return handleJson(res);
}

export async function fetchSkills(): Promise<SkillInfo[]> {
  const res = await fetch(`${API_BASE}/api/skills`);
  const body = await handleJson<{ skills: SkillInfo[] }>(res);
  return body.skills;
}

export async function fetchPlugins(): Promise<PluginInfo[]> {
  const res = await fetch(`${API_BASE}/api/plugins`);
  const body = await handleJson<{ plugins: PluginInfo[] }>(res);
  return body.plugins;
}

/** Runs a configured backend plugin (e.g. "github") against an already-saved
 * file — generalizes the old one-off pushToGitHub(). */
export async function runPlugin(pluginId: string, path: string): Promise<PluginRunResult> {
  const res = await fetch(`${API_BASE}/api/plugins/${encodeURIComponent(pluginId)}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path }),
  });
  return handleJson(res);
}

/** Streams a generation request as newline-delimited JSON events. Pass an
 * AbortSignal (e.g. from an AbortController) to let the caller stop it. */
export async function streamGenerate(
  req: GenerateRequest,
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/generate/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
    signal,
  });
  if (!res.ok || !res.body) {
    _throwForDetail(await _errorDetail(res));
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let newlineIndex: number;
    while ((newlineIndex = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, newlineIndex).trim();
      buffer = buffer.slice(newlineIndex + 1);
      if (line) onEvent(JSON.parse(line));
    }
  }
  if (buffer.trim()) onEvent(JSON.parse(buffer));
}

export interface SaveEditPayload {
  path: string;
  content_type: ContentType;
  text?: string;
  quiz?: Quiz;
  outline?: Outline;
  source?: string;
}

export async function saveEdit(
  payload: SaveEditPayload
): Promise<{ saved_path: string; display_path: string; source?: string; gif_data_uri?: string }> {
  const res = await fetch(`${API_BASE}/api/save-edit`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleJson(res);
}

export function downloadUrl(path: string): string {
  return `${API_BASE}/api/download?path=${encodeURIComponent(path)}`;
}

export function quizPlayerUrl(path: string): string {
  return `${API_BASE}/api/quiz-player?path=${encodeURIComponent(path)}`;
}

export async function fetchSettings(): Promise<SettingsInfo> {
  const res = await fetch(`${API_BASE}/api/settings`);
  return handleJson(res);
}

export async function saveSettings(update: SettingsUpdate): Promise<SettingsInfo> {
  const res = await fetch(`${API_BASE}/api/settings`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(update),
  });
  return handleJson(res);
}

export function terminalWebSocketUrl(): string {
  const url = new URL(API_BASE);
  const proto = url.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${url.host}/ws/terminal`;
}
