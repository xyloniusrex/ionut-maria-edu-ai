import { useEffect, useState } from "react";

import {
  createMemory,
  deleteMemory,
  fetchMemories,
  MemoriesSnapshot,
  Memory,
  saveMemorySettings,
  SkillInfo,
  SubjectProfile,
  updateMemory,
} from "../api";

/** Saved memories: short facts about this class that every generation they
 * apply to is told about.
 *
 * One component, mounted in two places — the settings page's own section
 * and the debug terminal's side drawer — because both are places a teacher
 * is already looking at the state of the system and realises "the model
 * should know this". Duplicating the CRUD in two shapes would have meant
 * two things to keep correct.
 *
 * Memories save immediately, unlike every settings section: each one is a
 * record, not a preference, and a half-typed draft of a record is not
 * something to preserve across a panel switch.
 */

const GRADES = [
  { value: 0, label: "Preg." },
  { value: 1, label: "I" },
  { value: 2, label: "II" },
  { value: 3, label: "III" },
  { value: 4, label: "IV" },
];

interface Props {
  subjects: SubjectProfile[];
  skills: SkillInfo[];
  /** The current sidebar selection, so the panel can say which memories
   * would actually reach the next generation. */
  currentSubject?: string;
  currentGrade?: number;
  compact?: boolean;
  onChanged?: (snapshot: MemoriesSnapshot) => void;
}

function scopeSummary(memory: Memory, subjects: SubjectProfile[], skills: SkillInfo[]): string {
  const parts: string[] = [];
  const subject = subjects.find((s) => s.id === memory.subject);
  parts.push(subject ? subject.label : "toate materiile");
  parts.push(
    memory.grades.length === 0
      ? "toate clasele"
      : memory.grades.map((g) => GRADES.find((x) => x.value === g)?.label || g).join(", ")
  );
  if (memory.skills.length > 0) {
    parts.push(
      memory.skills.map((id) => skills.find((s) => s.id === id)?.label || id).join(", ")
    );
  }
  return parts.join(" · ");
}

export default function MemoriesPanel({
  subjects,
  skills,
  currentSubject = "",
  currentGrade,
  compact,
  onChanged,
}: Props) {
  const [snapshot, setSnapshot] = useState<MemoriesSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [newText, setNewText] = useState("");
  const [newSubject, setNewSubject] = useState("");
  const [newGrades, setNewGrades] = useState<number[]>([]);
  const [newSkills, setNewSkills] = useState<string[]>([]);
  const [editing, setEditing] = useState<{ id: string; text: string } | null>(null);

  function apply(next: MemoriesSnapshot) {
    setSnapshot(next);
    onChanged?.(next);
  }

  async function load() {
    try {
      apply(await fetchMemories(currentSubject, currentGrade));
      setError(null);
    } catch (err: any) {
      setError(err?.message || "Memoriile nu s-au putut încărca.");
    }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentSubject, currentGrade]);

  async function run(action: () => Promise<MemoriesSnapshot>) {
    setBusy(true);
    setError(null);
    try {
      apply(await action());
    } catch (err: any) {
      setError(err?.message || "Operația a eșuat.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAdd() {
    const text = newText.trim();
    if (!text) return;
    await run(() => createMemory({ text, subject: newSubject, grades: newGrades, skills: newSkills }));
    setNewText("");
  }

  async function handleSaveEdit() {
    if (!editing) return;
    const { id, text } = editing;
    setEditing(null);
    await run(() => updateMemory(id, { text }));
  }

  const items = snapshot?.items || [];
  const stats = snapshot?.stats;
  const maxLen = snapshot?.limits.max_text_len || 400;

  return (
    <div className={compact ? "memories memories-compact" : "memories"}>
      {error && <p className="hint-error">{error}</p>}

      {stats && (
        <p className="hint">
          {stats.total === 0
            ? "Nicio memorie salvată. Scrie mai jos ce vrei ca modelul să țină minte la fiecare generare."
            : `${stats.total} memorii, ${stats.enabled_count} active. Pentru selecția curentă se aplică ${stats.applying} (maximum ${stats.max_in_prompt} per generare).`}
        </p>
      )}

      <div className="memory-add">
        <textarea
          rows={compact ? 2 : 3}
          maxLength={maxLen}
          placeholder="Ex: Clasa a III-a B are 24 de elevi, 3 cu CES. / Nu folosi exemple cu animale de companie."
          value={newText}
          onChange={(e) => setNewText(e.target.value)}
        />
        <div className="memory-scope">
          <select value={newSubject} onChange={(e) => setNewSubject(e.target.value)}>
            <option value="">Toate materiile</option>
            {subjects.map((subject) => (
              <option key={subject.id} value={subject.id}>
                {subject.emoji} {subject.label}
              </option>
            ))}
          </select>
          <div className="chip-picker chip-picker-tight">
            {GRADES.map((grade) => (
              <button
                key={grade.value}
                type="button"
                className={newGrades.includes(grade.value) ? "chip chip-on" : "chip"}
                onClick={() =>
                  setNewGrades((prev) =>
                    prev.includes(grade.value)
                      ? prev.filter((g) => g !== grade.value)
                      : [...prev, grade.value]
                  )
                }
              >
                {grade.label}
              </button>
            ))}
            {newGrades.length === 0 && <span className="hint">toate clasele</span>}
          </div>
        </div>
        {!compact && (
          <div className="chip-picker chip-picker-tight">
            {skills.map((skill) => (
              <button
                key={skill.id}
                type="button"
                className={newSkills.includes(skill.id) ? "chip chip-on" : "chip"}
                onClick={() =>
                  setNewSkills((prev) =>
                    prev.includes(skill.id) ? prev.filter((s) => s !== skill.id) : [...prev, skill.id]
                  )
                }
              >
                {skill.emoji} {skill.label}
              </button>
            ))}
            {newSkills.length === 0 && <span className="hint">toate tipurile de material</span>}
          </div>
        )}
        <div className="button-row">
          <button onClick={handleAdd} disabled={busy || !newText.trim()}>
            Adaugă memoria
          </button>
        </div>
      </div>

      <ul className="memory-list">
        {items.map((memory) => (
          <li key={memory.id} className={memory.enabled ? "memory-item" : "memory-item memory-off"}>
            <input
              type="checkbox"
              checked={memory.enabled}
              title={memory.enabled ? "Activă — se trimite modelului" : "Inactivă"}
              onChange={(e) => run(() => updateMemory(memory.id, { enabled: e.target.checked }))}
            />
            <div className="memory-body">
              {editing?.id === memory.id ? (
                <textarea
                  rows={2}
                  maxLength={maxLen}
                  value={editing.text}
                  autoFocus
                  onChange={(e) => setEditing({ id: memory.id, text: e.target.value })}
                  onBlur={handleSaveEdit}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      handleSaveEdit();
                    }
                    if (e.key === "Escape") setEditing(null);
                  }}
                />
              ) : (
                <span
                  className="memory-text"
                  title="Click pentru a edita"
                  onClick={() => setEditing({ id: memory.id, text: memory.text })}
                >
                  {memory.text}
                </span>
              )}
              <span className="hint memory-scope-label">{scopeSummary(memory, subjects, skills)}</span>
            </div>
            <button
              className="button-secondary button-small"
              onClick={() => run(() => deleteMemory(memory.id))}
              disabled={busy}
              title="Șterge memoria"
            >
              ✕
            </button>
          </li>
        ))}
      </ul>

      {snapshot && !compact && (
        <div className="settings-row">
          <div className="settings-row-label">
            <span>Memorii trimise modelului</span>
            <span className="hint settings-row-hint">
              Oprit, memoriile rămân salvate dar nu mai sunt trimise. Limita e numărul maxim care
              ajunge într-un singur prompt (cele mai recente întâi) — peste ~12 fapte scurte, un model
              începe să le ignore pe unele.
            </span>
          </div>
          <div className="settings-row-control">
            <label className="settings-toggle">
              <input
                type="checkbox"
                checked={snapshot.settings.enabled}
                onChange={(e) => run(() => saveMemorySettings({ enabled: e.target.checked }))}
              />
              <span>Active</span>
            </label>
            <span className="settings-number">
              <input
                type="number"
                min={1}
                max={40}
                value={snapshot.settings.max_in_prompt}
                onChange={(e) =>
                  run(() => saveMemorySettings({ max_in_prompt: Number(e.target.value) || 12 }))
                }
              />
              <span className="hint">max. per generare</span>
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
