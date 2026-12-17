"use client";

import type { RouteOut } from "@/lib/api";
import { googleMapsUrl, type HandoffStop } from "@/lib/handoff";

type Props = {
  route: RouteOut;
  label: string;               // "Safest", "Fastest", ...
  mode: string;                // travel mode of the comparison
  compact?: boolean;           // small "Go" pill for the phone summary strip
  stops?: HandoffStop[];       // Phase 6.7: planned stops become Google waypoints
};

/** Opens the selected route in Google Maps (the app on phones) with voice navigation. */
export default function NavigateButton({ route, label, mode, compact, stops = [] }: Props) {
  const coords = (route.geometry as { coordinates?: number[][] }).coordinates ?? [];
  if (coords.length < 2) return null;

  // Decided at click time: the waypoint limit depends on the browser (3 on mobile, 9 elsewhere)
  function open(e: React.MouseEvent<HTMLAnchorElement>) {
    const mobile = window.matchMedia("(max-width: 767px), (pointer: coarse)").matches;
    e.currentTarget.href = googleMapsUrl(coords, { mode, mobile, stops });
  }
  const href = googleMapsUrl(coords, { mode, mobile: false, stops });

  if (compact) {
    return (
      <a
        href={href}
        onClick={open}
        // the summary strip is also the sheet's drag handle: don't let it swallow the tap
        onPointerDown={(e) => e.stopPropagation()}
        target="_blank"
        rel="noopener noreferrer"
        className="readout ml-3 rounded-md bg-accent px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-on-accent"
      >
        Go ↗
      </a>
    );
  }

  return (
    <div>
      <a
        href={href}
        onClick={open}
        target="_blank"
        rel="noopener noreferrer"
        className="flex w-full items-center justify-between rounded-[10px] bg-accent px-4 py-3 font-mono text-xs font-semibold uppercase tracking-[0.16em] text-on-accent shadow-glow transition hover:brightness-110"
      >
        <span className="min-w-0">
          <span className="block">▶ Navigate</span>
          <span className="mt-0.5 block text-[10px] font-medium tracking-[0.12em] opacity-80">
            {label} route{stops.length > 0 && ` · ${stops.length} stop${stops.length > 1 ? "s" : ""}`}
          </span>
        </span>
        <span className="shrink-0 whitespace-nowrap text-[10px] opacity-80">Google Maps ↗</span>
      </a>
      <p className="mt-1.5 text-[11px] leading-snug text-muted">
        {stops.length > 0 ? "Your stops are added in order; " : ""}
        Google follows this route through a few checkpoints and may adjust between them.
        The safety analysis stays here in RouteWise.
      </p>
    </div>
  );
}
