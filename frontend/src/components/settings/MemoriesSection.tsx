import MemoriesPanel from "../MemoriesPanel";
import { SectionProps } from "./common";
import { Section } from "./controls";

/** Saved memories, in the settings page. The panel itself is shared with
 * the terminal's side drawer — see components/MemoriesPanel.tsx. */
export default function MemoriesSection({ settings }: SectionProps) {
  return (
    <Section
      title="Memorii salvate"
      description="Lucruri despre clasa ta pe care modelul trebuie să le țină minte la fiecare generare — câte una pe rând, fiecare cu propriul domeniu (o materie, anumite clase, anumite tipuri de material). Spre deosebire de promptul de stil, o memorie e un fapt, nu un ton: „clasa are 24 de elevi, 3 cu CES”, „la matematică folosim bețișoare”, „nu folosi exemple cu animale de companie”."
    >
      <MemoriesPanel subjects={settings.subjects.subjects} skills={settings.skills} />
    </Section>
  );
}
