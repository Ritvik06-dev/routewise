"use client";

import type { RouteOut } from "@/lib/api";
import { formatKm } from "@/lib/format";
import {
  chosenStops, formatClock, openText, STOP_META, stopName, stopNoun, type StopChoice,
} from "@/lib/stops";

type Props = {
  route: RouteOut;
  choice: StopChoice;
  onChange: (choice: StopChoice) => void;
};

/**
 * Phase 6.7: the places to stop at on the selected route, in driving order.
 * ↻ swaps to the next-best open place of that kind, ✕ drops the stop.
 */
export default function StopsPanel({ route, choice, onChange }: Props) {
  const plans = route.stops ?? [];
  if (plans.length === 0) return null;

  const kept = chosenStops(route, choice);
  const removed = plans.filter((p) => p.options.length > 0 && (choice[p.category] ?? 0) < 0);
  const missing = plans.filter((p) => p.options.length === 0);

  const set = (category: string, index: number) => onChange({ ...choice, [category]: index });

  return (
    <div className="rounded-[10px] border border-line bg-surface p-4">
      <div className="mb-3 flex items-center justify-between">
        <span className="hud-label">Planned stops</span>
        <span className="readout text-[11px] text-muted">{kept.length} on this route</span>
      </div>

      <ol className="space-y-2">
        {kept.map(({ number, category, option, index, total }) => (
          <li key={category} className="flex items-start gap-3 rounded-md border border-line bg-surface-2 px-3 py-2">
            <span className="readout mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-semibold text-on-accent">
              {number}
            </span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm text-fg">
                <span aria-hidden className="mr-1.5">{STOP_META[category]?.icon}</span>
                {stopName(option)}
              </div>
              <div className="readout mt-0.5 text-[11px] text-muted">
                {formatKm(option.along_m)} in · ~{formatClock(option.eta)} ·{" "}
                <span className={`whitespace-nowrap ${option.hours_source === "assumed" ? "text-warn" : "text-good"}`}>
                  {openText(option)}
                </span>
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {total > 1 && (
                <button
                  type="button"
                  onClick={() => set(category, (index + 1) % total)}
                  title={`Another ${stopNoun(category)} (${index + 1} of ${total})`}
                  className="readout rounded-sm border border-line px-1.5 py-0.5 text-[11px] text-muted transition hover:border-line-strong hover:text-fg"
                >
                  ↻ {index + 1}/{total}
                </button>
              )}
              <button
                type="button"
                onClick={() => set(category, -1)}
                aria-label={`Remove ${stopName(option)}`}
                className="readout rounded-sm border border-line px-1.5 py-0.5 text-[11px] text-muted transition hover:border-danger hover:text-danger"
              >
                ✕
              </button>
            </div>
          </li>
        ))}
      </ol>

      {(removed.length > 0 || missing.length > 0) && (
        <div className="mt-3 space-y-1.5">
          {removed.map((p) => (
            <button
              key={p.category}
              type="button"
              onClick={() => set(p.category, 0)}
              className="hud-label block text-accent transition hover:brightness-125"
            >
              + Add the {stopNoun(p.category)} stop back
            </button>
          ))}
          {missing.map((p) => (
            <p key={p.category} className="text-[11px] text-warn">
              {STOP_META[p.category]?.icon} No {stopNoun(p.category)} open on this route when you
              pass - try another route or time.
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
