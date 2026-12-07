import { ReactNode, useEffect, useState } from "react";

/** The shared vocabulary of the settings page.
 *
 * Every section used to build its own rows, its own save button and its
 * own status line, which is why no two of them behaved quite the same: one
 * saved on change, one on blur, one on a button; one showed a status
 * message, one didn't. With a dozen sections and several hundred
 * individual knobs that stops being a cosmetic problem — a teacher cannot
 * tell whether a change took effect.
 *
 * So: one draft hook (`useDraft`) with one rule — nothing is saved until
 * you press Save, and the Save bar tells you when there is something
 * unsaved — plus one set of row primitives every section composes.
 */

export function Section({
  title,
  description,
  children,
}: {
  title: string;
  description?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="settings-section">
      <h3>{title}</h3>
      {description && <p className="hint settings-section-hint">{description}</p>}
      {children}
    </section>
  );
}

export function Row({
  label,
  hint,
  children,
  wide,
}: {
  label: string;
  hint?: ReactNode;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <div className={wide ? "settings-row settings-row-wide" : "settings-row"}>
      <div className="settings-row-label">
        <span>{label}</span>
        {hint && <span className="hint settings-row-hint">{hint}</span>}
      </div>
      <div className="settings-row-control">{children}</div>
    </div>
  );
}

export function Toggle({
  label,
  hint,
  checked,
  onChange,
  disabled,
}: {
  label: string;
  hint?: ReactNode;
  checked: boolean;
  onChange: (value: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <label className={disabled ? "settings-toggle settings-toggle-disabled" : "settings-toggle"}>
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>
        {label}
        {hint && <span className="hint settings-row-hint">{hint}</span>}
      </span>
    </label>
  );
}

export function NumberBox({
  value,
  min,
  max,
  step,
  onChange,
  suffix,
}: {
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (value: number) => void;
  suffix?: string;
}) {
  return (
    <span className="settings-number">
      <input
        type="number"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => {
          const parsed = Number(e.target.value);
          onChange(Number.isFinite(parsed) ? Math.max(min, Math.min(max, parsed)) : min);
        }}
      />
      {suffix && <span className="hint">{suffix}</span>}
    </span>
  );
}

export function RangeBoxes({
  low,
  high,
  min,
  max,
  onChange,
}: {
  low: number;
  high: number;
  min: number;
  max: number;
  onChange: (low: number, high: number) => void;
}) {
  return (
    <span className="settings-range">
      <NumberBox value={low} min={min} max={max} onChange={(v) => onChange(v, Math.max(v, high))} />
      <span className="settings-range-sep">–</span>
      <NumberBox value={high} min={min} max={max} onChange={(v) => onChange(Math.min(low, v), v)} />
    </span>
  );
}

export function Select({
  value,
  options,
  onChange,
}: {
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

/** A multi-select rendered as toggle chips. Used for the list-valued
 * per-subject overrides (which diagram templates a subject may use, which
 * slide roles its decks follow) — a native multi-select is unusable with
 * a mouse and gives no hint that order matters. */
export function ChipPicker({
  options,
  selected,
  onChange,
  emptyLabel,
}: {
  options: { value: string; label: string }[];
  selected: string[];
  onChange: (values: string[]) => void;
  emptyLabel?: string;
}) {
  function toggle(value: string) {
    onChange(selected.includes(value) ? selected.filter((v) => v !== value) : [...selected, value]);
  }
  return (
    <div className="chip-picker">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          className={selected.includes(option.value) ? "chip chip-on" : "chip"}
          onClick={() => toggle(option.value)}
        >
          {option.label}
        </button>
      ))}
      {selected.length === 0 && emptyLabel && <span className="hint">{emptyLabel}</span>}
    </div>
  );
}

export interface DraftState<T> {
  draft: T;
  set: <K extends keyof T>(key: K, value: T[K]) => void;
  patch: (values: Partial<T>) => void;
  replace: (values: T) => void;
  dirty: boolean;
  reset: () => void;
}

/** Draft state for one section: edits are local until saved, `dirty` says
 * whether there is anything to save, and a new server value (after a save
 * elsewhere, or a reload) replaces the draft only while it is clean — so
 * a background refresh can never silently discard half-typed input. */
export function useDraft<T extends object>(value: T): DraftState<T> {
  const [draft, setDraft] = useState<T>(value);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    if (!dirty) setDraft(value);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(value)]);

  return {
    draft,
    set: (key, v) => {
      setDraft((prev) => ({ ...prev, [key]: v }));
      setDirty(true);
    },
    patch: (values) => {
      setDraft((prev) => ({ ...prev, ...values }));
      setDirty(true);
    },
    replace: (values) => {
      setDraft(values);
      setDirty(true);
    },
    dirty,
    reset: () => {
      setDraft(value);
      setDirty(false);
    },
  };
}

export function SaveBar({
  onSave,
  onReset,
  dirty,
  saving,
  status,
  saveLabel,
  resetLabel,
  children,
}: {
  onSave: () => void;
  onReset?: () => void;
  dirty: boolean;
  saving: boolean;
  status?: { text: string; isError: boolean } | null;
  saveLabel?: string;
  resetLabel?: string;
  children?: ReactNode;
}) {
  return (
    <div className="settings-savebar">
      <button onClick={onSave} disabled={saving || !dirty}>
        {saving ? "Se salvează..." : saveLabel || "Salvează"}
      </button>
      {onReset && (
        <button className="button-secondary" onClick={onReset} disabled={saving}>
          {resetLabel || "Valori implicite"}
        </button>
      )}
      {children}
      {dirty && !saving && <span className="hint settings-dirty">modificări nesalvate</span>}
      {status && <span className={status.isError ? "hint-error" : "hint-ok"}>{status.text}</span>}
    </div>
  );
}

/** The save/status plumbing every section repeats: run an async save, keep
 * one status line, never leave a spinner on after an error. */
export function useSaver(onDone?: () => void) {
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<{ text: string; isError: boolean } | null>(null);

  async function run(action: () => Promise<unknown>, successText: string) {
    setSaving(true);
    setStatus(null);
    try {
      await action();
      setStatus({ text: successText, isError: false });
      onDone?.();
    } catch (err: any) {
      setStatus({ text: err?.message || "Salvarea a eșuat.", isError: true });
    } finally {
      setSaving(false);
    }
  }

  return { saving, status, setStatus, run };
}
