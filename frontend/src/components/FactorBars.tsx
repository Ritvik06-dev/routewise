import type { FactorOut } from "@/lib/api";
import { FACTOR_LABELS } from "@/lib/format";

type Props = { factors: FactorOut[] };

export default function FactorBars({ factors }: Props) {
  // factors with weight 0 don't count for this user, so don't show them
  const visible = factors.filter((f) => f.weight > 0);

  return (
    <ul className="mt-4 space-y-3">
      {visible.map((f) => {
        const lowConfidence = f.confidence < 0.5;
        return (
          <li key={f.name}>
            <div className="flex items-baseline justify-between text-xs">
              <span className="font-medium text-slate-700">
                {FACTOR_LABELS[f.name] ?? f.name}
              </span>
              <span className="text-slate-500">+{f.contribution.toFixed(1)}</span>
            </div>

            <div className="mt-1 h-1.5 rounded-full bg-slate-100">
              <div
                className={`h-1.5 rounded-full bg-emerald-500 ${lowConfidence ? "opacity-40" : ""}`}
                style={{ width: `${Math.round(f.score * 100)}%` }}
              />
            </div>

            <p className="mt-0.5 text-[11px] text-slate-400">
              {f.detail}
              {lowConfidence && " · limited data"}
            </p>
          </li>
        );
      })}
    </ul>
  );
}