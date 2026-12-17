"use client";

import type { PersonaOut } from "@/lib/api";

type Props = {
  personas: PersonaOut[];
  selected: string | null;
  onSelect: (id: string | null) => void;
};

export default function PersonaChips({ personas, selected, onSelect }: Props) {
  return (
    <div className="flex flex-wrap gap-2">
      {personas.map((p) => {
        const active = selected === p.id;
        return (
          <button
            key={p.id}
            type="button"
            title={p.description}
            aria-pressed={active}
            onClick={() => onSelect(active ? null : p.id)}
            className={`rounded-md border px-3 py-1.5 font-mono text-[11px] uppercase tracking-[0.12em] transition ${
              active
                ? "border-accent bg-accent/10 text-accent"
                : "border-line text-muted hover:border-line-strong hover:text-fg"
            }`}
          >
            {p.label}
          </button>
        );
      })}
    </div>
  );
}
