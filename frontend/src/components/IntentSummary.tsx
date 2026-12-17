"use client";

import type { ParseResponse } from "@/lib/api";
import { MODE_LABELS, PERSONA_LABELS } from "@/lib/format";

/** "Here's what the AI understood" - shown after /parse-intent. */
export default function IntentSummary({ parsed }: { parsed: ParseResponse }) {
  const { intent } = parsed;
  const tags = [
    PERSONA_LABELS[intent.persona] ?? intent.persona,
    MODE_LABELS[intent.travel_mode] ?? intent.travel_mode,
    intent.time_of_day === "unspecified" ? null : intent.time_of_day.replace("_", " "),
  ].filter((t): t is string => Boolean(t));

  return (
    <div className="rounded-lg border border-line bg-surface-2 p-3">
      <div className="mb-2 flex items-center justify-between">
        <span className="hud-label">Parsed intent</span>
        <span className="readout text-[10px] uppercase tracking-[0.12em] text-muted" title={parsed.error ?? undefined}>
          {parsed.source === "llm" ? "AI" : "Fallback"} · {(parsed.latency_ms / 1000).toFixed(1)}s
        </span>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {tags.map((t) => (
          <span key={t} className="rounded-md border border-line bg-surface px-2 py-0.5 font-mono text-[11px] uppercase tracking-wider text-fg">
            {t}
          </span>
        ))}
        {intent.essentials.map((e) => (
          <span key={e} className="rounded-md border border-warn/40 bg-warn/10 px-2 py-0.5 font-mono text-[11px] uppercase tracking-wider text-warn">
            needs {e.replace("_", " ")}
          </span>
        ))}
      </div>
    </div>
  );
}
