export const API_BASE =
  (import.meta as any).env?.VITE_BACKEND_URL || "http://localhost:8000";

export interface ModelInfo {
  id: string;
  label: string;
  good_for: string[];
}

export interface GenerateRequest {
  model: string;
  grade: number;
  subject: string;
  topic: string;
  content_type: "lectie" | "poveste" | "quiz" | "prezentare" | "animatie";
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

export interface SettingsInfo {
  has_api_key: boolean;
  custom_system_prompt: string;
}

export interface SettingsUpdate {
  api_key?: string;
  custom_system_prompt?: string;
  clear_api_key?: boolean;
}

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

export async function generateText(
  req: GenerateRequest
): Promise<{ text: string }> {
  const res = await fetch(`${API_BASE}/api/generate/text`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  return handleJson(res);
}

export async function generateQuiz(
  req: GenerateRequest
): Promise<{ quiz: Quiz }> {
  const res = await fetch(`${API_BASE}/api/generate/quiz`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  return handleJson(res);
}

export async function generateAnimation(
  req: GenerateRequest
): Promise<{ html: string }> {
  const res = await fetch(`${API_BASE}/api/generate/animation`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  return handleJson(res);
}

export async function generatePresentation(
  req: GenerateRequest
): Promise<{ blob: Blob; filename: string }> {
  const res = await fetch(`${API_BASE}/api/generate/presentation`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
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
  const disposition = res.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename="(.+)"/);
  const filename = match ? match[1] : "prezentare.pptx";
  const blob = await res.blob();
  return { blob, filename };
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
