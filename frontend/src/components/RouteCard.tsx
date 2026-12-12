import type { RouteOut } from "@/lib/api";
import FactorBars from "./FactorBars";

export type RouteLabel = "Safest" | "Fastest" | "Fastest & Safest" | "Alternative";

type Props = {
  route: RouteOut;
  label: RouteLabel;
  selected: boolean;
  extraMinutes?: number;   // only for the Safest card: how much slower than Fastest
  onSelect: () => void;
};

/**
 * TODO(Ritvik): the Fastest vs Safest comparison card - the heart of the UI.
 *
 * Show, top to bottom:
 *   1. The label as a badge: "Safest" emerald, "Fastest" slate, "Fastest & Safest" emerald.
 *   2. The score big, e.g. "82/100", coloured by band:
 *        >= 70 emerald, 50-69 amber, < 50 red   (write a small scoreColor(score) helper)
 *      and the confidence small next to it: "confidence 68%".
 *   3. Time and distance: formatMinutes(route.minutes) · formatKm(route.distance_m)
 *      and, if extraMinutes > 0, "+X min vs fastest".
 *   4. Three key stats from route.stats (values are `unknown`, so wrap them: Number(...)):
 *        stats.open_places    -> "18 places open on the way"
 *        stats.longest_gap_m  -> "longest empty stretch: 800 m"  (formatMeters)
 *        stats.cameras        -> "12 CCTV cameras"
 *   5. <FactorBars factors={route.factors} />
 *
 * The whole card is a <button onClick={onSelect}> so clicking it highlights the route on
 * the map. When `selected`, give it a ring, e.g. "ring-2 ring-emerald-500".
 * Helpers: formatMinutes, formatKm, formatMeters, formatPercent in "@/lib/format".
 *
 * The placeholder below works so the page runs; replace it with your version.
 */
export default function RouteCard({ route, label, selected, onSelect }: Props) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`w-full rounded-xl border bg-white p-4 text-left ${
        selected ? "border-emerald-600" : "border-slate-200"
      }`}
    >
      <div className="text-xs uppercase text-slate-500">{label}</div>
      <div className="text-2xl font-semibold">{Math.round(route.score)}/100</div>
      <div className="text-sm text-slate-600">
        {Math.round(route.minutes)} min · {(route.distance_m / 1000).toFixed(1)} km
      </div>
      <FactorBars factors={route.factors} />
    </button>
  );
}
