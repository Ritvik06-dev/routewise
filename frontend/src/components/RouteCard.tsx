import type { RouteOut } from "@/lib/api";
import { formatMeters, formatMinutes, MODE_TAGS, splitMinutes } from "@/lib/format";
import FactorBars from "./FactorBars";

export type RouteLabel = "Safest" | "Fastest" | "Fastest & Safest" | "Alternative";

type Props = {
  route: RouteOut;
  label: RouteLabel;
  selected: boolean;
  extraMinutes?: number;
  mode?: string;            // travel mode the times are for, e.g. "driving"
  onSelect: () => void;
};

/** Score bands: >= 70 good, 50-69 caution, < 50 poor. */
function scoreColor(score: number): string {
  if (score >= 70) return "text-good";
  if (score >= 50) return "text-warn";
  return "text-danger";
}

export default function RouteCard({ route, label, selected, extraMinutes, mode, onSelect }: Props) {
  const isSafe = label === "Safest" || label === "Fastest & Safest";
  // stats arrive as `unknown` from the API types, so convert them to numbers
  const openPlaces = Number(route.stats.open_places ?? 0);
  const longestGap = Number(route.stats.longest_gap_m ?? 0);
  const cameras = Number(route.stats.cameras ?? 0);
  const time = splitMinutes(route.minutes);
  const modeTag = mode ? MODE_TAGS[mode] : undefined;

  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={`w-full rounded-[10px] border bg-surface p-4 text-left transition ${
        selected ? "border-accent shadow-glow" : "border-line hover:border-line-strong"
      }`}
    >
      {/* header: role + how it was found */}
      <div className="flex items-center justify-between">
        <span className={`font-mono text-[11px] font-semibold uppercase tracking-[0.16em] ${isSafe ? "text-accent" : "text-muted"}`}>
          {isSafe ? "◆" : "▸"} {label}
        </span>
        <div className="flex items-center gap-2">
          {route.origin === "safety_search" && <span className="hud-label">via safety search</span>}
          {modeTag && (
            <span className="hud-label rounded-sm border border-line px-1.5 py-0.5 text-fg" title="Travel mode">
              <span aria-hidden>{modeTag.icon}</span> {modeTag.label}
            </span>
          )}
        </div>
      </div>

      {/* main readout: score | time + distance */}
      <div className="mt-3 flex items-end justify-between">
        <div className="flex items-baseline gap-1">
          <span className={`readout text-5xl font-semibold leading-none ${scoreColor(route.score)}`}>
            {Math.round(route.score)}
          </span>
          <span className="readout text-sm text-faint">/100</span>
        </div>
        <div className="text-right">
          <div className="readout text-xl leading-none text-fg" aria-label={formatMinutes(route.minutes)}>
            {time.h > 0 && (
              <>
                {time.h}
                <span className="ml-0.5 mr-1.5 text-[11px] text-muted">H</span>
              </>
            )}
            {time.h > 0 ? String(time.m).padStart(2, "0") : time.m}
            <span className="ml-1 text-[11px] text-muted">MIN</span>
          </div>
          <div className="readout mt-1 text-xs text-muted">{(route.distance_m / 1000).toFixed(1)} KM</div>
          {/* Phase 6.8: where the time comes from */}
          {route.timing === "traffic" ? (
            <div className="hud-label mt-1 text-[9px] text-good" title="Travel time from TomTom's live and typical traffic for this route">
              ● traffic
            </div>
          ) : route.timing === "traffic_area" ? (
            <div className="hud-label mt-1 text-[9px] text-good" title="TomTom couldn't time this exact route, so we used its traffic pace between the same two points">
              ◐ traffic ≈
            </div>
          ) : (
            <div className="hud-label mt-1 text-[9px]" title="No traffic data: estimated with a time-of-day factor">
              ○ estimated
            </div>
          )}
        </div>
      </div>

      {/* confidence meter + detour */}
      <div className="mt-3 flex items-center gap-2">
        <span className="hud-label">Conf</span>
        <div className="h-1 flex-1 rounded-sm bg-surface-2" title="How much of this score comes from real data rather than assumptions">
          <div className="h-1 rounded-sm bg-muted" style={{ width: `${Math.round(route.confidence)}%` }} />
        </div>
        <span className="readout text-[11px] text-muted">{Math.round(route.confidence)}%</span>
        {extraMinutes !== undefined && extraMinutes > 0 && (
          <span className="readout ml-2 rounded-sm border border-warn/40 bg-warn/10 px-1.5 py-0.5 text-[10px] uppercase text-warn">
            +{formatMinutes(extraMinutes)}
          </span>
        )}
      </div>

      {/* key stats */}
      <div className="mt-3 grid grid-cols-3 gap-2">
        <Stat value={String(openPlaces)} label="Open places" />
        <Stat value={formatMeters(longestGap)} label="Max dark gap" />
        <Stat value={String(cameras)} label="CCTV" />
      </div>

      <FactorBars factors={route.factors} />
    </button>
  );
}

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="rounded-md border border-line bg-surface-2 px-2 py-2">
      <div className="readout text-base font-semibold text-fg">{value}</div>
      <div className="hud-label mt-0.5 text-[9px]">{label}</div>
    </div>
  );
}
