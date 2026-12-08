import { useEffect, useMemo, useState } from "react";

import { fetchSettings, resetSettings, saveSettings, SettingsInfo, SettingsUpdate } from "../api";
import AgentsSection from "./settings/AgentsSection";
import ContentSection from "./settings/ContentSection";
import DeckSection from "./settings/DeckSection";
import DrawingSection from "./settings/DrawingSection";
import FilesSection from "./settings/FilesSection";
import MemoriesSection from "./settings/MemoriesSection";
import PedagogySection from "./settings/PedagogySection";
import ProviderSection from "./settings/ProviderSection";
import SignatureSection from "./settings/SignatureSection";
import { SectionProps } from "./settings/common";
import SubjectsSection from "./settings/SubjectsSection";
import TerminalSection from "./settings/TerminalSection";

/** The settings page.
 *
 * It used to be one scrolling column of ten independent `.field` blocks,
 * which worked while there were ten things to set. There are now well over
 * a hundred — thirteen subject profiles, fourteen agent roles, four house
 * styles, the memories — and a single column is the wrong shape for that:
 * nothing is findable, related knobs sit paragraphs apart, and every
 * section had grown its own save behaviour.
 *
 * So: a left nav of named groups, one group visible at a time, a filter
 * that searches group titles *and* their keywords (so "temperatura" finds
 * Agenți and "harta" finds Materii), and one shared set of controls with
 * one save rule — see `settings/controls.tsx`.
 *
 * Each group is a component taking the same `SectionProps`: the server
 * snapshot, a save that returns the next snapshot, and a reset. Adding a
 * group is one entry in `GROUPS` plus one component.
 */

interface Group {
  id: string;
  label: string;
  emoji: string;
  // Searched alongside the label, so a teacher who thinks in terms of
  // "cheie API" or "slide-uri" lands on the right group without knowing
  // how the settings happen to be grouped.
  keywords: string;
  render: (props: SectionProps) => JSX.Element;
}

const GROUPS: Group[] = [
  {
    id: "provider",
    label: "Model și conexiune",
    emoji: "🔌",
    keywords: "cheie api nvidia token model implicit timeout secunde conexiune catalog căutare automată caută modele găsit automat rezervă",
    render: (props) => <ProviderSection {...props} />,
  },
  {
    id: "pedagogy",
    label: "Pedagogie și stil",
    emoji: "✍️",
    keywords: "prompt personalizat stil ton lungime detaliu valori implicite emoji rime",
    render: (props) => <PedagogySection {...props} />,
  },
  {
    id: "signature",
    label: "Semnătură",
    emoji: "🖋️",
    keywords: "semnatura nume autor profesor scoala titlu functie semnat credit",
    render: (props) => <SignatureSection {...props} />,
  },
  {
    id: "subjects",
    label: "Materii",
    emoji: "📚",
    keywords:
      "materie matematica romana stiinte istorie geografie civica muzica arte sport engleza religie vocabular diagrame harta reguli roluri temă model",
    render: (props) => <SubjectsSection {...props} />,
  },
  {
    id: "agents",
    label: "Agenți",
    emoji: "🧩",
    keywords:
      "agenti subagenti pipeline paralel reincercari temperatura tokeni model rezerva timeout verificare arhitect slide secțiune întrebare",
    render: (props) => <AgentsSection {...props} />,
  },
  {
    id: "deck",
    label: "Prezentări",
    emoji: "📊",
    keywords: "prezentare powerpoint pptx slide tema culoare font marime text notite diagrame numerotare",
    render: (props) => <DeckSection {...props} />,
  },
  {
    id: "content",
    label: "Lecții, povești, quiz",
    emoji: "📘",
    keywords: "lectie poveste quiz secțiuni cuvinte lungime recapitulare intrebare variante dificultate explicatii",
    render: (props) => <ContentSection {...props} />,
  },
  {
    id: "drawing",
    label: "Desene și diagrame",
    emoji: "🎨",
    keywords: "desen liber matplotlib sandbox ilustratie diagrama sablon",
    render: (props) => <DrawingSection {...props} />,
  },
  {
    id: "memories",
    label: "Memorii salvate",
    emoji: "🧠",
    keywords: "memorii memorie tine minte clasa elevi ces fapte context",
    render: (props) => <MemoriesSection {...props} />,
  },
  {
    id: "terminal",
    label: "Terminal",
    emoji: "🖥️",
    keywords: "terminal shell fish bash autocomplete sugestii istoric font depanare",
    render: (props) => <TerminalSection {...props} />,
  },
  {
    id: "files",
    label: "Salvare și integrări",
    emoji: "💾",
    keywords: "salvare desktop subfolder github onedrive powerpoint online export plugin",
    render: (props) => <FilesSection {...props} />,
  },
];

interface Props {
  open: boolean;
  onClose: () => void;
}

export default function SettingsPanel({ open, onClose }: Props) {
  const [settings, setSettings] = useState<SettingsInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeId, setActiveId] = useState(GROUPS[0].id);
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!open) return;
    fetchSettings()
      .then((s) => {
        setSettings(s);
        setError(null);
      })
      .catch((err) => setError(err.message));
  }, [open]);

  const visibleGroups = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return GROUPS;
    const matches = GROUPS.filter(
      (group) =>
        group.label.toLowerCase().includes(needle) || group.keywords.includes(needle)
    );
    return matches.length > 0 ? matches : GROUPS;
  }, [query]);

  useEffect(() => {
    if (!visibleGroups.some((group) => group.id === activeId) && visibleGroups.length > 0) {
      setActiveId(visibleGroups[0].id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visibleGroups]);

  if (!open) return null;

  const active = GROUPS.find((group) => group.id === activeId) || GROUPS[0];

  // Every section saves through here, so the snapshot in state is always
  // what the server just confirmed — no section keeps its own copy of the
  // settings, which is what used to let two sections disagree.
  const sectionProps: SectionProps | null = settings
    ? {
        settings,
        onSave: async (update: SettingsUpdate) => setSettings(await saveSettings(update)),
        onReset: async (target: string, id?: string) => setSettings(await resetSettings(target, id)),
      }
    : null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel settings-panel" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>Setări</h2>
          <button className="modal-close" onClick={onClose}>
            ✕
          </button>
        </div>

        {error && <p className="hint-error">{error}</p>}
        {!settings && !error && <p className="hint">Se încarcă setările...</p>}

        {settings && sectionProps && (
          <div className="settings-shell">
            <nav className="settings-nav">
              <input
                className="settings-search"
                type="search"
                placeholder="Caută o setare..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              {visibleGroups.map((group) => (
                <button
                  key={group.id}
                  className={group.id === activeId ? "settings-nav-item active" : "settings-nav-item"}
                  onClick={() => setActiveId(group.id)}
                >
                  <span className="settings-nav-emoji">{group.emoji}</span>
                  {group.label}
                </button>
              ))}
            </nav>
            <div className="settings-body">
              <h3 className="settings-body-title">
                {active.emoji} {active.label}
              </h3>
              {active.render(sectionProps)}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
