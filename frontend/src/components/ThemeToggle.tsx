"use client";

import type { ResolvedTheme, ThemeMode } from "@/lib/theme";

type Props = {
  mode: ThemeMode;
  theme: ResolvedTheme;
  onChange: (mode: ThemeMode) => void;
};

const OPTIONS: { value: ThemeMode; label: string }[] = [
  { value: "auto", label: "Auto" },
  { value: "day", label: "Day" },
  { value: "night", label: "Night" },
];

/** Auto / Day / Night override, shown over the map like a cockpit switch. */
export default function ThemeToggle({ mode, theme, onChange }: Props) {
  return (
    <div
      role="group"
      aria-label="Map theme"
      className="flex items-center gap-1 rounded-lg border border-line bg-surface p-1 font-mono text-[10px] uppercase tracking-[0.14em] shadow-lg"
    >
      {OPTIONS.map((o) => {
        const active = mode === o.value;
        return (
          <button
            key={o.value}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(o.value)}
            className={`rounded-md px-2.5 py-1 transition ${
              active ? "bg-accent text-on-accent" : "text-muted hover:bg-surface-2 hover:text-fg"
            }`}
          >
            {o.label}
          </button>
        );
      })}
      {mode === "auto" && (
        <span className="px-1.5 text-faint" title="Auto: day 06:00-18:30, night otherwise">
          · {theme}
        </span>
      )}
    </div>
  );
}
