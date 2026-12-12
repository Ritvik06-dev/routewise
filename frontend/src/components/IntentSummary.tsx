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
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
      <div className="mb-2 flex items-center justify-between text-xs text-slate-500">
        <span>Understood as</span>
        <span title={parsed.error ?? undefined}>
          {parsed.source === "llm" ? "AI" : "keyword fallback"} ·{" "}
          {(parsed.latency_ms / 1000).toFixed(1)} s
        </span>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {tags.map((t) => (
          <span key={t} className="rounded-md bg-white px-2 py-0.5 text-slate-700 shadow-sm">
            {t}
          </span>
        ))}
        {intent.essentials.map((e) => (
          <span key={e} className="rounded-md bg-amber-100 px-2 py-0.5 text-amber-800">
            needs {e.replace("_", " ")}
          </span>
        ))}
      </div>
    </div>
  );
}
