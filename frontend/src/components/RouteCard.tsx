import type { RouteOut } from "@/lib/api";
import { formatKm, formatMeters, formatMinutes } from "@/lib/format";
import FactorBars from "./FactorBars";

export type RouteLabel = "Safest" | "Fastest" | "Fastest & Safest" | "Alternative";

type Props = {
  route: RouteOut;
  label: RouteLabel;
  selected: boolean;
  extraMinutes?: number;
  onSelect: () => void;
};

/** Score bands: >= 70 good, 50-69 okay, < 50 poor. */
function scoreColor(score: number): string {
  if (score >= 70) return "text-emerald-600";
  if (score >= 50) return "text-amber-500";
  return "text-red-600";
}

const BADGE_STYLE: Record<RouteLabel, string> = {
  "Safest": "bg-emerald-100 text-emerald-800",
  "Fastest & Safest": "bg-emerald-100 text-emerald-800",
  "Fastest": "bg-slate-100 text-slate-700",
  "Alternative": "bg-slate-100 text-slate-500",
};

export default function RouteCard({ route, label, selected, extraMinutes, onSelect }: Props) {
  // stats arrive as `unknown` from the API types, so convert them to numbers
  const openPlaces = Number(route.stats.open_places ?? 0);
  const longestGap = Number(route.stats.longest_gap_m ?? 0);
  const cameras = Number(route.stats.cameras ?? 0);

  return (
    <button
      type="button"
      onClick={onSelect}
      className={`w-full rounded-xl border bg-white p-4 text-left transition hover:shadow-md ${
        selected ? "border-emerald-500 ring-2 ring-emerald-500" : "border-slate-200"
      }`}
    >
      {/* 1. label badge */}
      <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${BADGE_STYLE[label]}`}>
        {label}
      </span>

      {/* 2. score + confidence */}
      <div className="mt-2 flex items-baseline gap-2">
        <span className={`text-3xl font-bold ${scoreColor(route.score)}`}>
          {Math.round(route.score)}
        </span>
        <span className="text-sm text-slate-400">/100</span>
        <span
          className="ml-auto text-xs text-slate-500"
          title="How much of this score comes from real data rather than assumptions"
        >
          confidence {Math.round(route.confidence)}%
        </span>
      </div>

      {/* 3. time and distance */}
      <div className="mt-1 text-sm text-slate-600">
        {formatMinutes(route.minutes)} · {formatKm(route.distance_m)}
        {extraMinutes !== undefined && extraMinutes > 0 && (
          <span className="ml-2 text-amber-600">+{Math.round(extraMinutes)} min vs fastest</span>
        )}
      </div>

      {/* 4. key stats */}
      <div className="mt-3 grid grid-cols-3 gap-2 text-center">
        <Stat value={String(openPlaces)} label="open places" />
        <Stat value={formatMeters(longestGap)} label="longest empty stretch" />
        <Stat value={String(cameras)} label="CCTV cameras" />
      </div>

      {/* 5. breakdown */}
      <FactorBars factors={route.factors} />
    </button>
  );
}

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="rounded-lg bg-slate-50 px-2 py-1.5">
      <div className="text-sm font-semibold text-slate-800">{value}</div>
      <div className="text-[10px] leading-tight text-slate-500">{label}</div>
    </div>
  );
}