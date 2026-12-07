import { SettingsInfo, SettingsUpdate } from "../../api";

/** What every settings section is handed: the current server snapshot, a
 * save that returns the new snapshot, and a reset for the sections whose
 * "default" is the absence of a stored value (see
 * backend/app/routers/settings.py's ResetRequest). */
export interface SectionProps {
  settings: SettingsInfo;
  onSave: (update: SettingsUpdate) => Promise<void>;
  onReset: (target: string, id?: string) => Promise<void>;
}

// Fonts PowerPoint ships with on both Windows and macOS — a deck that
// names a font the teacher's machine lacks silently re-renders in
// something else, so this is a closed list rather than free text.
export const FONT_CHOICES = [
  "Calibri",
  "Arial",
  "Verdana",
  "Tahoma",
  "Georgia",
  "Times New Roman",
  "Trebuchet MS",
];

export const GRADE_LABELS: Record<number, string> = {
  0: "Pregătitoare",
  1: "Clasa I",
  2: "Clasa a II-a",
  3: "Clasa a III-a",
  4: "Clasa a IV-a",
};

export const DIFFICULTY_LABELS: Record<string, string> = {
  usor: "Ușor — doar recunoaștere",
  mixt: "Mixt — de la ușor la aplicare",
  greu: "Greu — aplicare și raționament",
};

export const STAGE_LABELS: Record<string, string> = {
  plan: "Plan (apelul pe care îl vezi scris live)",
  write: "Scriere",
  visual: "Ilustrații",
  review: "Verificare",
};
