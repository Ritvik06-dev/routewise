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
            onClick={() => onSelect(active ? null : p.id)}
            className={`rounded-full border px-3 py-1.5 text-sm transition ${
              active
                ? "border-emerald-600 bg-emerald-600 text-white"
                : "border-slate-300 bg-white text-slate-700 hover:border-emerald-500"
            }`}
          >
            {p.label}
          </button>
        );
      })}
    </div>
  );
}
