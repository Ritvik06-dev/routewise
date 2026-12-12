import type { FactorOut } from "@/lib/api";

type Props = { factors: FactorOut[] };

/**
 * TODO(Ritvik): the score breakdown - one row per factor.
 *
 * Each FactorOut has:
 *   name          e.g. "lighting"          -> show FACTOR_LABELS[name] (from "@/lib/format")
 *   score         0-1                      -> bar width:  style={{ width: `${score * 100}%` }}
 *   contribution  points out of 100        -> e.g. "+13.2"
 *   weight        0-1, how much it counts  -> hide rows with weight 0
 *   confidence    0-1                      -> fade the bar (e.g. opacity-50) when < 0.5
 *   detail        plain English            -> small grey text under the bar
 *
 * Tailwind bar recipe: an outer <div className="h-1.5 rounded-full bg-slate-100"> with an
 * inner <div className="h-1.5 rounded-full bg-emerald-500" style={{ width: ... }} />
 *
 * The placeholder below works so the page runs; replace it with your version.
 */
export default function FactorBars({ factors }: Props) {
  return (
    <ul className="mt-3 space-y-1 text-xs text-slate-600">
      {factors.map((f) => (
        <li key={f.name}>
          {f.name}: {Math.round(f.score * 100)}%
        </li>
      ))}
    </ul>
  );
}
