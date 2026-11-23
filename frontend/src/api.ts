export const API_BASE =
  (import.meta as any).env?.VITE_BACKEND_URL || "http://localhost:8000";

export interface ModelInfo {
  id: string;
  label: string;
  good_for: string[];
}

export type ContentType = "lectie" | "poveste" | "quiz" | "prezentare" | "animatie";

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

export interface SettingsInfo {
  has_api_key: boolean;
  custom_system_prompt: string;
  save_subfolder: string;
  model_timeout_seconds: number;
}

export interface SettingsUpdate {
  api_key?: string;
  custom_system_prompt?: string;
  clear_api_key?: boolean;
  save_subfolder?: string;
  model_timeout_seconds?: number;
}

export type GenerateResult =
  | { kind: "text"; text: string }
  | { kind: "quiz"; quiz: Quiz }
  | { kind: "animation"; source: string; gif_data_uri: string }
  | { kind: "presentation"; outline: Outline };

export type StreamEvent =
  | { phase: "connecting" }
  | { phase: "generating" }
  | { phase: "thinking"; text: string }
  | { phase: "delta"; text: string }
  | { phase: "processing" }
  | { phase: "save_error"; detail: string }
  | { phase: "done"; result: GenerateResult; saved_path: string | null; display_path: string | null }
  | { phase: "error"; detail: string };

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function fetchModels(): Promise<{ models: ModelInfo[]; live_available: string[] | null }> {
  const res = await fetch(`${API_BASE}/api/models`);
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
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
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
