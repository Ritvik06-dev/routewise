import type { FactorOut } from "@/lib/api";
import { FACTOR_LABELS } from "@/lib/format";

type Props = { factors: FactorOut[] };

/** Score breakdown: one telemetry bar per factor, sorted by points contributed. */
export default function FactorBars({ factors }: Props) {
  // factors with weight 0 don't count for this user, so don't show them
  const visible = factors.filter((f) => f.weight > 0);

  return (
    <ul className="mt-4 space-y-3">
      {visible.map((f) => {
        const lowConfidence = f.confidence < 0.5;
        return (
          <li key={f.name}>
            <div className="flex items-baseline justify-between gap-2 text-xs">
              <span className="text-fg">{FACTOR_LABELS[f.name] ?? f.name}</span>
              <span className="readout text-muted">
                {lowConfidence && <span className="mr-2 text-[10px] uppercase tracking-wider text-warn">low data</span>}
                +{f.contribution.toFixed(1)}
              </span>
            </div>
            <div className="mt-1 h-1 rounded-sm bg-surface-2">
              <div
                className={`h-1 rounded-sm bg-accent ${lowConfidence ? "opacity-40" : ""}`}
                style={{ width: `${Math.round(f.score * 100)}%` }}
              />
            </div>
            <p className="mt-1 text-[11px] leading-snug text-muted">{f.detail}</p>
          </li>
        );
      })}
    </ul>
  );
}
