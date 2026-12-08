import type { FitMetrics, SlideFit } from "./slideFit";

export type { FitMetrics, SlideFit };

export const API_BASE = import.meta.env.VITE_BACKEND_URL || "http://localhost:8000";

export interface ModelInfo {
  id: string;
  label: string;
  good_for: string[];
  supports_tools?: boolean;
  // False = the model answered nothing at all in the backend's last probe
  // (see backend/app/services/catalog.py). Such a model hangs rather than
  // erroring, so the picker has to say so up front.
  responsive?: boolean;
  // Found by the model finder on this key but not in the curated catalog.
  discovered?: boolean;
  // What the model finder measured on this key (absent = not probed).
  probe?: ModelProbe;
}

/** One of the model finder's task runs: a Romanian quiz question for
 * "a + b", graded mechanically (see backend/app/services/model_finder.py). */
export interface ModelProbeRun {
  verdict: string;
  detail?: string;
  seconds: number | null;
  tool_call?: boolean;
  finish_reason?: string | null;
  reasoning_chars?: number;
  diacritics?: boolean;
}

export interface ModelProbe {
  id: string;
  verdict: string;
  // Romanian label for `verdict`, filled in by /api/models.
  verdict_label?: string;
  detail?: string;
  responsive?: boolean;
  supports_tools?: boolean;
  diacritics?: boolean;
  first_token_seconds?: number;
  task_seconds?: number | null;
  reasoning_chars?: number;
  runs?: ModelProbeRun[];
}

export interface ProbeStatus {
  running: boolean;
  done?: number;
  total?: number;
  skipped?: number;
  current?: string[];
  error?: string | null;
  probed_at: number | null;
  stale: boolean;
  recommended: { default: string; fallback: string };
  models?: Record<string, ModelProbe>;
  verdicts?: Record<string, string>;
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

/** Mirrors `E_STREAM_TRUNCATED` in backend/app/errors.py. It lives here
 * too because by the time it fires the connection to the server is
 * already gone, so the server cannot be the one to describe it. */
const STREAM_TRUNCATED: HarnessErrorInfo = {
  code: "E_STREAM_TRUNCATED",
  what: "Legătura cu serverul s-a întrerupt în timpul generării, înainte de a primi rezultatul.",
  why:
    "Serverul backend a repornit în timpul generării (se repornește singur la orice modificare " +
    "a codului din backend/app), containerul a fost oprit, sau rețeaua locală a picat.",
  how:
    "Apasă din nou „Generează”. Dacă se repetă des, verifică fereastra în care rulează " +
    "„docker compose up” — o repornire a backend-ului apare acolo ca „Reloading...”.",
};

export interface GenerateRequest {
  model: string;
  grade: number;
  subject: string;
  // The subject profile's id (see backend/app/services/subjects.py). Sent
  // alongside the human label, which the prompts still use; the server
  // falls back to matching the label when this is absent.
  subject_id?: string;
  topic: string;
  content_type: ContentType;
  // The three writing options picked before generating. Omitted or unknown
  // values fall back server-side to the teacher's saved defaults.
  tone?: string;
  length?: string;
  detail?: string;
  // An exact number of slides for this one generation, overriding the
  // house style's range. Omitted (not 0) when the sidebar is on
  // "Automat", and never sent by a non-presentation skill.
  slide_count?: number;
}

/** One of the pre-generation writing pickers (ton / lungime / detaliu).
 * Server-driven (see backend/app/services/style_options.py), so adding a
 * fourth group or another choice needs no frontend change. */
export interface StyleGroup {
  key: string;
  label: string;
  hint: string;
  default: string;
  choices: { value: string; label: string }[];
}

export interface StyleOptions {
  groups: StyleGroup[];
  defaults: Record<string, string>;
}

/** One school subject's profile: how the harness writes, illustrates and
 * structures material for it. Server-driven (backend/app/services/
 * subjects.py), so the picker, the prompts and the per-subject
 * fine-tuning panel all read the same list. */
export interface SubjectProfile {
  id: string;
  label: string;
  emoji: string;
  motif: string;
  focus: string;
  grades: number[];
  writing_rules: string[];
  vocabulary: string[];
  avoid: string[];
  visual_templates: string[];
  slide_arc: string[];
  example_hint: string;
  allows_foreign_language: boolean;
}

/** The teacher's overrides for one subject. Every field's "unset" value
 * means inherit: "" for text/select, [] for lists, 0 for the counts. */
export interface SubjectOverrides {
  enabled: boolean;
  label: string;
  extra_prompt: string;
  rules_extra: string;
  vocabulary_extra: string;
  avoid_extra: string;
  visual_templates: string[];
  slide_arc: string[];
  theme: string;
  model: string;
  tone: string;
  length: string;
  detail: string;
  slides_min: number;
  slides_max: number;
  bullets_min: number;
  bullets_max: number;
}

export interface SubjectsManifest {
  subjects: SubjectProfile[];
  overrides: Record<string, SubjectOverrides>;
  override_defaults: SubjectOverrides;
  visual_templates: { value: string; label: string }[];
  slide_roles: { value: string; label: string }[];
}

/** One agent role: a distinct model call the harness makes, with its own
 * tunable model/temperature/token budget. See backend/app/services/
 * agents.py — "plan" is the streamed call, every other stage is a
 * subagent of a per-slide / per-section / per-question agent. */
export interface AgentRole {
  id: string;
  label: string;
  description: string;
  stage: "plan" | "write" | "visual" | "review";
  skills: string[];
  required: boolean;
  defaults: { enabled: boolean; model: string; temperature: number; max_tokens: number };
}

export interface AgentRoleOverrides {
  enabled?: boolean;
  model?: string;
  temperature?: number;
  max_tokens?: number;
}

export interface PipelineSettings {
  pipeline: boolean;
  max_parallel: number;
  retries: number;
  // After the configured retries, try one last time on the model measured
  // reliable for bounded calls — the fix for a reasoning model that
  // returns an empty response every time with the same prompt.
  fallback_model: boolean;
  skills_off: string[];
}

export interface AgentsManifest {
  roles: AgentRole[];
  stored: Record<string, AgentRoleOverrides>;
  pipeline: PipelineSettings;
  pipeline_defaults: PipelineSettings;
  plan_role_by_skill: Record<string, string>;
  model_choices: { value: string; label: string }[];
}

/** One saved memory: a short fact about this class, injected into every
 * generation it applies to. Empty scope fields mean "all". */
export interface Memory {
  id: string;
  text: string;
  subject: string;
  grades: number[];
  skills: string[];
  enabled: boolean;
  created_at: number;
  updated_at: number;
}

export interface MemoriesSnapshot {
  items: Memory[];
  settings: { enabled: boolean; max_in_prompt: number };
  stats: { total: number; enabled_count: number; applying: number; max_in_prompt: number };
  limits: { max_text_len: number; max_items: number };
}

/** House style for the prose skills (lecție/poveste) — the deck
 * section's counterpart. */
export interface TextSettings {
  sections_min: number;
  sections_max: number;
  words_min: number;
  words_max: number;
  include_recap: boolean;
  include_question: boolean;
  include_illustration: boolean;
}

export interface QuizSettings {
  questions: number;
  options: number;
  include_explanations: boolean;
  difficulty: string;
}

export interface TerminalSettings {
  shell: string;
  font_size: number;
  seed_history: boolean;
  show_memories: boolean;
}

export interface TerminalInfo {
  settings: TerminalSettings;
  available: string[];
  effective: string;
  warning: string | null;
  greeting: string[];
}

/** What the agents did, as the result carries it back. One entry per
 * slide / section / question, so the editor can show which units were
 * corrected instead of the teacher having to guess. */
export interface AgentReport {
  pipeline: string;
  slides?: { index: number; heading: string; steps: AgentStep[]; fixes: string[]; diagram: string | null }[];
  sections?: { index: number; heading: string; role: string }[];
  questions?: { index: number; target: string; difficulty: string }[];
  steps?: AgentStep[];
  fixes?: string[];
  diagram_count?: number;
  fix_count?: number;
  shape?: string;
}

export interface AgentStep {
  step: string;
  status: string;
  detail?: string;
}

/** A live agent event from the generation stream: which unit (agent) is
 * doing which step, and how it went. */
export interface AgentEvent {
  agent: string;
  label: string;
  step: string;
  status: "start" | "ok" | "fail" | "skip" | "off";
  role?: string;
  role_label?: string;
  model?: string;
  seconds?: number;
  detail?: string;
  // Both set by services/agents.call: `fallback` on a step that only
  // succeeded because it was retried on the reliable model, `cold` on a
  // "start" whose role was routed there up front after recent failures.
  // Surfaced in the UI, so they belong in the type rather than being
  // read through a cast.
  fallback?: boolean;
  cold?: boolean;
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

/** One rectangle on the slide, in inches — the same unit the .pptx is
 * built in, so a box dragged in the editor is written to the file
 * verbatim (see `pptx_builder.box_override`, which re-clamps it). */
export interface SlideBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Per-slide position overrides, present only once something has been
 * dragged: absent means "use the house-style geometry", which is what
 * every generated deck starts out as. */
export interface SlideBoxes {
  body?: SlideBox;
  diagram?: SlideBox;
}

export interface OutlineBoxes {
  title?: SlideBox;
  subtitle?: SlideBox;
}

export interface Slide {
  heading: string;
  bullets: string[];
  notes?: string;
  boxes?: SlideBoxes;
}

export interface Outline {
  title: string;
  subtitle?: string;
  slides: Slide[];
  // The cover slide's own overrides. On the outline rather than on a
  // slide because the cover is not one of `slides` — it is generated
  // from the title and subtitle.
  boxes?: OutlineBoxes;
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

/** The slide geometry the .pptx was actually drawn with, in inches —
 * mirrors `pptx_builder.LAYOUT`. The editor's canvas is laid out from
 * these numbers (scaled to the canvas with CSS container units), so it
 * shows the real rectangle each element occupies on the slide rather than
 * a hand-tuned approximation. Typed loosely on purpose: a new decorative
 * element added to the builder shouldn't need a type change here.
 */
export interface SlideGeometry {
  slide: { w: number; h: number };
  cover: Record<string, any>;
  content: Record<string, any>;
  closing: Record<string, any>;
}

/** The whole house style a generated deck was built with: its geometry,
 * the text metrics behind the autofit (see `slideFit.ts`), the fonts, and
 * the structural toggles the editor has to honour. Mirrors
 * `pptx_builder.layout_manifest`. */
export interface PresentationLayout {
  geometry: SlideGeometry;
  metrics: FitMetrics;
  // The two theme pictures the .pptx actually embeds (the cover's
  // illustrated panel and the corner badge), as data URIs — rendered
  // small by the backend, since no stylesheet could reproduce nine
  // per-subject flat-icon silhouettes. Null for a result generated
  // before this field existed.
  images: { hero: string; badge: string } | null;
  font: string;
  body_font_size: number;
  closing_title: string;
  include_closing_slide: boolean;
  include_notes: boolean;
  show_slide_numbers: boolean;
  bullets_min: number;
  bullets_max: number;
  slides_min: number;
  slides_max: number;
  // The credit line the .pptx actually carries, already assembled from
  // the three signature fields (Setări → Semnătură). Empty when no name
  // is set or decks are unsigned — the canvas then draws nothing.
  signature: string[];
  // The smallest box the drag handles may produce, matching
  // `pptx_builder.MIN_BOX_IN` so the editor cannot create a rectangle
  // the server would clamp back.
  min_box_in: number;
}

export interface Illustration {
  title: string;
  data_uri: string;
}

// A plugin's own settings values, masked: a "password" field never echoes
// its raw value, only whether one is stored.
export type PluginSettingsValues = Record<string, string | { has_value: boolean }>;

/** The house style every generated .pptx is rendered with — the look
 * (theme/fonts/colors) and the structure (slide and bullet counts, which
 * standard slides are present). Mirrors backend
 * settings_store.DECK_DEFAULTS; the server coerces and clamps, so every
 * field here always comes back present and valid. */
export interface DeckSettings {
  theme: string;
  font: string;
  primary_color: string;
  accent_color: string;
  slides_min: number;
  slides_max: number;
  bullets_min: number;
  bullets_max: number;
  body_font_size: number;
  include_notes: boolean;
  include_diagrams: boolean;
  include_closing_slide: boolean;
  show_slide_numbers: boolean;
}

/** Whether the illustration subagents may write their own matplotlib code
 * (see backend/app/services/free_drawing.py) instead of only filling a
 * fixed template. */
export interface DrawingSettings {
  free_drawing: boolean;
}

/** Who signs the material (Setări → Semnătură). Mirrors backend
 * settings_store.AUTHOR_DEFAULTS; an empty `name` signs nothing at all,
 * which is what a fresh install looks like. */
export interface AuthorSettings {
  name: string;
  title: string;
  school: string;
  prefix: string;
  sign_decks: boolean;
  sign_texts: boolean;
}

export interface SettingsInfo {
  // No timeout here: a generation has no deadline at all, and ⏹ is the
  // only thing that stops one.
  provider: { has_api_key: boolean; default_model: string };
  author: AuthorSettings;
  author_defaults: AuthorSettings;
  // The signature exactly as it will be rendered, assembled server-side
  // — so the panel shows the result instead of asking the teacher to
  // picture how three fields get joined into two lines.
  author_preview: string[];
  pedagogy: { custom_system_prompt: string } & Record<string, string>;
  style_groups: StyleGroup[];
  drawing: DrawingSettings;
  save: { subfolder: string };
  deck: DeckSettings;
  deck_defaults: DeckSettings;
  deck_theme_choices: { value: string; label: string }[];
  text: TextSettings;
  text_defaults: TextSettings;
  quiz: QuizSettings;
  quiz_defaults: QuizSettings;
  quiz_difficulties: string[];
  agents: AgentsManifest;
  subjects: SubjectsManifest;
  memories: { settings: { enabled: boolean; max_in_prompt: number }; stats: MemoriesSnapshot["stats"] };
  terminal: {
    settings: TerminalSettings;
    defaults: TerminalSettings;
    available: string[];
    effective: string;
    warning: string | null;
  };
  skills: SkillInfo[];
  plugins: Record<string, PluginInfo & { values: PluginSettingsValues }>;
}

export interface SettingsUpdate {
  provider?: { nvidia_api_key?: string; default_model?: string };
  author?: Partial<AuthorSettings>;
  pedagogy?: { custom_system_prompt?: string } & Record<string, string | undefined>;
  drawing?: Partial<DrawingSettings>;
  save?: { subfolder?: string };
  deck?: Partial<DeckSettings>;
  text?: Partial<TextSettings>;
  quiz?: Partial<QuizSettings>;
  agents?: { pipeline?: Partial<PipelineSettings>; roles?: Record<string, AgentRoleOverrides> };
  subjects?: Record<string, Partial<SubjectOverrides>>;
  terminal?: Partial<TerminalSettings>;
  plugins?: Record<string, Record<string, string>>;
}

export type GenerateResult =
  | { kind: "text"; text: string; illustration?: Illustration | null; agents?: AgentReport }
  | { kind: "quiz"; quiz: Quiz; agents?: AgentReport }
  | { kind: "animation"; source: string; gif_data_uri: string; agents?: AgentReport }
  | {
      kind: "presentation";
      agents?: AgentReport;
      subject?: { id: string; label: string };
      outline: Outline;
      diagrams?: (string | null)[];
      theme?: PresentationTheme;
      layout?: PresentationLayout;
      // One entry per slide, pre-computed server-side so the editor opens
      // already agreeing with the saved file; it recomputes from
      // `layout.metrics` as the teacher edits.
      fit?: SlideFit[];
    };

/** The editor's current artifact, in the one envelope both
 * `/api/save-edit` and `/api/refine/stream` take — so the same object is
 * what gets saved and what gets handed to the follow-up agent. */
export type ArtifactEnvelope =
  | { outline: Outline }
  | { quiz: Quiz }
  | { text: string }
  | { source: string };

/** Everything the follow-up agent needs to know about the material it is
 * being asked to change. Captured when the generation finished, not read
 * from the sidebar at send time: a follow-up is about the material on
 * screen, and the sidebar may have moved on to the next topic. */
export interface RefineContext {
  model: string;
  grade: number;
  subject: string;
  subject_id?: string;
  topic: string;
  content_type: ContentType;
}

export interface RefineRequest extends RefineContext {
  instruction: string;
  artifact: ArtifactEnvelope;
  // Earlier instructions from this editing session, oldest first.
  history: string[];
}

/** The revised artifact. One of the four content fields is set, matching
 * the skill; `slide_map` comes back only for presentations. */
export interface RefinedArtifact {
  outline?: Outline;
  quiz?: Quiz;
  text?: string;
  source?: string;
  // new slide index -> the index it came from in the artifact that was
  // sent, or null for a slide the agent added. Used to carry each
  // slide's generated diagram across the change instead of dropping
  // every picture on every follow-up.
  slide_map?: (number | null)[];
}

export type RefineEvent =
  | { phase: "connecting" }
  | {
      phase: "pipeline";
      enabled: boolean;
      skill: string;
      subject: { id: string; label: string };
      model: string;
      stage: "refine";
    }
  | { phase: "generating" }
  | { phase: "retrying"; attempt: number; of: number; model?: string; fallback?: boolean }
  | { phase: "thinking"; text: string }
  | { phase: "delta"; text: string }
  | { phase: "done"; artifact: RefinedArtifact; summary: string[]; model: string }
  | ({ phase: "error" } & HarnessErrorInfo);

export type StreamEvent =
  | { phase: "connecting" }
  // Sent once, before the streamed call: whether the multi-agent
  // pipeline is on (so the streaming box can say it is showing a *plan*),
  // which subject profile matched, and which model is actually used.
  | {
      phase: "pipeline";
      enabled: boolean;
      skill: string;
      subject: { id: string; label: string };
      model: string;
      stage: "plan" | "content";
    }
  // One per subagent step, live, while the pipeline fans out.
  | ({ phase: "agent" } & AgentEvent)
  | { phase: "generating" }
  // The previous attempt returned nothing at all and is being retried
  // (see EMPTY_RESPONSE_ATTEMPTS in backend/app/routers/generate.py).
  | { phase: "retrying"; attempt: number; of: number; model?: string; fallback?: boolean }
  | { phase: "thinking"; text: string }
  | { phase: "delta"; text: string }
  // `elapsed_seconds` ticks every couple of seconds while the backend
  // builds diagrams/illustrations, so a long post-processing step
  // reads as progress rather than as a hang.
  | { phase: "processing"; elapsed_seconds?: number }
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

export interface ModelsResponse {
  models: ModelInfo[];
  live_available: string[] | null;
  // The model the sidebar starts on: the saved default, else the model
  // finder's pick, else the catalog's.
  default: string;
  probe: ProbeStatus;
}

export async function fetchModels(): Promise<ModelsResponse> {
  const res = await fetch(`${API_BASE}/api/models`);
  return handleJson(res);
}

export async function fetchProbe(): Promise<ProbeStatus> {
  const res = await fetch(`${API_BASE}/api/models/probe`);
  return handleJson(res);
}

/** Starts a fresh model search in the background; poll fetchProbe(). */
export async function startProbe(): Promise<ProbeStatus> {
  const res = await fetch(`${API_BASE}/api/models/probe`, { method: "POST" });
  return handleJson(res);
}

export async function fetchSkills(): Promise<SkillInfo[]> {
  const res = await fetch(`${API_BASE}/api/skills`);
  const body = await handleJson<{ skills: SkillInfo[] }>(res);
  return body.skills;
}

export async function fetchStyleOptions(): Promise<StyleOptions> {
  const res = await fetch(`${API_BASE}/api/style-options`);
  return handleJson(res);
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

/** Reads an NDJSON stream from `path`, handing each line to `onEvent`.
 *
 * Shared by the two endpoints that stream: generating material and
 * revising it. Both emit the same phase vocabulary and both end with
 * exactly one terminal event, so the "did this actually finish?" check
 * below — the thing that used to leave the UI spinning forever on a
 * backend restart — belongs here once rather than in each caller. */
async function _streamNdjson<E extends { phase: string }>(
  path: string,
  body: unknown,
  onEvent: (event: E) => void,
  signal: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) {
    _throwForDetail(await _errorDetail(res));
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  // Every generation ends with exactly one "done" or one "error" event.
  // A stream that stops without either did not finish — the backend
  // reloaded mid-generation (uvicorn --reload does this on any edit under
  // backend/app), the container restarted, or the connection dropped.
  // Returning normally there is what used to leave the UI spinning on
  // "Se procesează răspunsul..." forever with nothing to click.
  let terminated = false;

  const emit = (line: string) => {
    const event: E = JSON.parse(line);
    if (event.phase === "done" || event.phase === "error") terminated = true;
    onEvent(event);
  };

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let newlineIndex: number;
      while ((newlineIndex = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, newlineIndex).trim();
        buffer = buffer.slice(newlineIndex + 1);
        if (line) emit(line);
      }
    }
    if (buffer.trim()) emit(buffer);
  } catch (err: any) {
    // The caller's own stop button has to stay distinguishable from a
    // connection that died on its own.
    if (err?.name === "AbortError" || signal.aborted) throw err;
    // A dropped connection surfaces here as a low-level read failure
    // whose message ("terminated", "network error") says nothing a
    // teacher can act on. A clean close that simply stopped early falls
    // through to the same check below.
    throw new HarnessApiError({ ...STREAM_TRUNCATED, detail: String(err?.message || err) });
  }

  if (!terminated) throw new HarnessApiError(STREAM_TRUNCATED);
}

/** Streams a generation request as newline-delimited JSON events. Pass an
 * AbortSignal (e.g. from an AbortController) to let the caller stop it. */
export function streamGenerate(
  req: GenerateRequest,
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal
): Promise<void> {
  return _streamNdjson("/api/generate/stream", req, onEvent, signal);
}

/** Asks the follow-up agent to change the material the editor is showing.
 *
 * Writes nothing: the `done` event carries the revised artifact, and
 * saving it stays the teacher's own next action — which is what makes a
 * follow-up that got it wrong cost nothing but a re-read. */
export function streamRefine(
  req: RefineRequest,
  onEvent: (event: RefineEvent) => void,
  signal: AbortSignal
): Promise<void> {
  return _streamNdjson("/api/refine/stream", req, onEvent, signal);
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

/** Clears stored overrides so the code defaults apply again — the only
 * way to express "default" for the namespaced sections, where a default
 * is the absence of a stored value rather than a particular one. */
export async function resetSettings(target: string, id?: string): Promise<SettingsInfo> {
  const res = await fetch(`${API_BASE}/api/settings/reset`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target, id }),
  });
  return handleJson(res);
}

export async function fetchSubjects(): Promise<SubjectsManifest> {
  const res = await fetch(`${API_BASE}/api/subjects`);
  return handleJson(res);
}

export async function fetchMemories(subject = "", grade?: number): Promise<MemoriesSnapshot> {
  const params = new URLSearchParams();
  if (subject) params.set("subject", subject);
  if (grade !== undefined) params.set("grade", String(grade));
  const query = params.toString();
  const res = await fetch(`${API_BASE}/api/memories${query ? `?${query}` : ""}`);
  return handleJson(res);
}

export async function createMemory(body: {
  text: string;
  subject?: string;
  grades?: number[];
  skills?: string[];
}): Promise<MemoriesSnapshot> {
  const res = await fetch(`${API_BASE}/api/memories`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return handleJson(res);
}

export async function updateMemory(
  id: string,
  patch: Partial<Pick<Memory, "text" | "subject" | "grades" | "skills" | "enabled">>
): Promise<MemoriesSnapshot> {
  const res = await fetch(`${API_BASE}/api/memories/${encodeURIComponent(id)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
  return handleJson(res);
}

export async function deleteMemory(id: string): Promise<MemoriesSnapshot> {
  const res = await fetch(`${API_BASE}/api/memories/${encodeURIComponent(id)}`, { method: "DELETE" });
  return handleJson(res);
}

export async function saveMemorySettings(patch: {
  enabled?: boolean;
  max_in_prompt?: number;
}): Promise<MemoriesSnapshot> {
  const res = await fetch(`${API_BASE}/api/memories/settings`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
  return handleJson(res);
}

export async function fetchTerminalInfo(): Promise<TerminalInfo> {
  const res = await fetch(`${API_BASE}/api/terminal`);
  return handleJson(res);
}

export function terminalWebSocketUrl(): string {
  const url = new URL(API_BASE);
  const proto = url.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${url.host}/ws/terminal`;
}
