"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  compareRoutes, errorMessage, getPersonas, parseIntent,
  type CompareResponse, type ParseResponse, type PersonaOut, type Place,
} from "@/lib/api";
import { formatDeparture, formatMinutes, MODE_TAGS } from "@/lib/format";
import { useBottomSheet } from "@/lib/useBottomSheet";
import { useMapTheme } from "@/lib/useMapTheme";
import { chosenStops, STOP_META, stopName, type StopChoice } from "@/lib/stops";
import IntentSummary from "@/components/IntentSummary";
import PersonaChips from "@/components/PersonaChips";
import PlaceSearch from "@/components/PlaceSearch";
import NavigateButton from "@/components/NavigateButton";
import RouteCard, { type RouteLabel } from "@/components/RouteCard";
import StopsPanel from "@/components/StopsPanel";
import ThemeToggle from "@/components/ThemeToggle";

// MapLibre needs the browser (window, WebGL), so the map is never rendered on the server.
const RouteMap = dynamic(() => import("@/components/RouteMap"), {
  ssr: false,
  loading: () => <div className="h-full w-full animate-pulse bg-surface-2" />,
});

type Status = "idle" | "parsing" | "routing";

const STATUS_TEXT: Record<Status, string> = {
  idle: "Ready",
  parsing: "Parsing intent",
  routing: "Scoring routes",
};

const NO_CHOICE: StopChoice = {}; // stable default, so memoised stops don't rebuild every render

export default function Home() {
  const { mode, theme, setMode } = useMapTheme();
  const sheet = useBottomSheet("half");
  const resultsRef = useRef<HTMLElement | null>(null);
  const [personas, setPersonas] = useState<PersonaOut[]>([]);
  const [text, setText] = useState("");
  const [persona, setPersona] = useState<string | null>(null);
  const [start, setStart] = useState<Place | null>(null);
  const [end, setEnd] = useState<Place | null>(null);
  const [parsed, setParsed] = useState<ParseResponse | null>(null);
  const [parsedFor, setParsedFor] = useState("");
  const [result, setResult] = useState<CompareResponse | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  // Phase 6.7: per route, which option is chosen for each stop (-1 = removed)
  const [stopChoices, setStopChoices] = useState<Record<number, StopChoice>>({});
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getPersonas().then(setPersonas).catch((e) => setError(errorMessage(e)));
  }, []);

  async function handleCompare() {
    if (!start || !end) {
      setError("Pick where you're starting from and where you're going.");
      return;
    }
    setError(null);
    try {
      // 1. Typed sentence -> AI form (skip if we already parsed this exact text)
      let current = parsed;
      const typed = text.trim();
      if (typed.length >= 2 && typed !== parsedFor) {
        setStatus("parsing");
        current = await parseIntent(typed);
        setParsed(current);
        setParsedFor(typed);
      }
      const intent = typed.length >= 2 ? current?.intent ?? null : null;

      // 2. Score the routes (typed intent wins over a persona chip)
      setStatus("routing");
      const res = await compareRoutes({
        start: { lat: start.lat, lon: start.lon },
        end: { lat: end.lat, lon: end.lon },
        intent,
        persona: intent ? null : persona,
      });
      setResult(res);
      setStopChoices({});
      setSelectedId(res.safest_id);
      sheet.setSnap("half");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setStatus("idle");
    }
  }

  const routeById = (id: number) => result?.routes.find((r) => r.id === id);
  const cards: { id: number; label: RouteLabel; extra?: number }[] = !result
    ? []
    : result.same_route
      ? [{ id: result.safest_id, label: "Fastest & Safest" }]
      : [
          { id: result.safest_id, label: "Safest", extra: result.extra_minutes },
          { id: result.fastest_id, label: "Fastest" },
        ];
  const others = result?.routes.filter(
    (r) => r.id !== result.fastest_id && r.id !== result.safest_id,
  ) ?? [];
  const busy = status !== "idle";
  const safest = result ? routeById(result.safest_id) : undefined;
  const selected = selectedId !== null ? routeById(selectedId) : undefined;
  const selectedLabel: string = cards.find((c) => c.id === selectedId)?.label ?? "Alternative";
  const shown = selected ?? safest;

  // planned stops of the selected route, for the map, the panel and Google Maps
  const stopChoice = (selected && stopChoices[selected.id]) || NO_CHOICE;
  const stops = useMemo(() => (selected ? chosenStops(selected, stopChoice) : []),
    [selected, stopChoice]);
  const mapStops = useMemo(() => stops.map((s) => ({
    lat: s.option.lat, lon: s.option.lon, number: s.number,
    icon: STOP_META[s.category]?.icon ?? "•", title: stopName(s.option),
  })), [stops]);
  const handoffStops = useMemo(() => stops.map((s) => s.option), [stops]);

  // bring the result cards into view (in the sidebar, or in the mobile sheet)
  useEffect(() => {
    if (result) resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [result]);

  return (
    <main className="relative h-dvh overflow-hidden bg-bg text-fg md:flex md:flex-row">
      {/* Phones: a draggable bottom sheet over a full-screen map. md+: a fixed sidebar. */}
      <aside
        ref={sheet.sheetRef}
        style={sheet.style}
        className={`fixed inset-x-0 bottom-0 z-20 flex h-[var(--sheet-h)] flex-col rounded-t-2xl border-t border-line-strong bg-surface shadow-[0_-16px_40px_-16px_rgba(0,0,0,0.5)] ${
          sheet.dragging ? "" : "transition-[height] duration-300 ease-out"
        } md:static md:z-auto md:h-full md:w-[440px] md:shrink-0 md:rounded-none md:border-t-0 md:border-r md:border-line md:shadow-none md:transition-none`}
      >
        {/* drag area: handle + header (only draggable on phones) */}
        <div {...sheet.handleProps} className="shrink-0 touch-none select-none md:touch-auto md:select-auto">
          <div className="flex justify-center pt-2 md:hidden" aria-hidden>
            <span className="h-1 w-10 rounded-full bg-line-strong" />
          </div>
          <header className="flex items-center justify-between border-b border-line px-5 py-3 md:py-4">
            <div>
              <div className="flex items-center gap-2 font-mono text-sm font-semibold tracking-[0.24em]">
                <span className="h-2 w-2 rounded-full bg-accent shadow-glow" />
                ROUTEWISE
              </div>
              <p className="mt-1 text-xs text-muted">Custom safety engine · Bengaluru</p>
            </div>
            <div className="flex items-center gap-2">
              <span className={`h-1.5 w-1.5 rounded-full ${busy ? "animate-pulse bg-warn" : "bg-good"}`} />
              <span className="hud-label">{STATUS_TEXT[status]}</span>
            </div>
          </header>

          {/* phone-only summary, visible even when the sheet is collapsed */}
          {result && shown && (
            <div className="flex items-center justify-between border-b border-line px-5 py-2 md:hidden">
              <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-accent">
                {/* shows whichever route is selected on the map, so "Go" matches it */}
                {selectedLabel === "Fastest" || selectedLabel === "Alternative" ? "▸" : "◆"} {selectedLabel}
                <span className="ml-2" title={MODE_TAGS[result.travel_mode]?.label}>
                  {MODE_TAGS[result.travel_mode]?.icon}
                </span>
              </span>
              <span className="readout flex items-center text-xs text-fg sm:text-sm">
                {Math.round(shown.score)}<span className="text-faint">/100</span>
                <span className="mx-2 text-faint">·</span>
                {formatMinutes(shown.minutes)}
                <span className="mx-2 text-faint">·</span>
                {(shown.distance_m / 1000).toFixed(1)} km
                <NavigateButton
                  route={shown}
                  label={selectedLabel}
                  mode={result.travel_mode}
                  stops={handoffStops}
                  compact
                />
              </span>
            </div>
          )}
        </div>

        <div className="hud-scroll flex-1 space-y-7 overflow-y-auto overscroll-contain p-5 pb-[max(1.5rem,env(safe-area-inset-bottom))]">
          {/* 01: what safety means */}
          <section className="space-y-3">
            <div className="hud-label">01 · Define safety</div>
            <h1 className="text-[22px] font-semibold leading-tight">
              What does <span className="text-accent">safety</span> mean to you?
            </h1>
            <textarea
              value={text}
              onFocus={() => sheet.setSnap("full")}
              onChange={(e) => {
                setText(e.target.value);
                if (e.target.value) setPersona(null);
              }}
              rows={3}
              placeholder="e.g. I deliver for Swiggy at night on my scooter, I need petrol pumps and puncture shops on the way"
              className="w-full resize-none rounded-lg border border-line bg-surface-2 px-3 py-2.5 text-sm leading-relaxed text-fg placeholder:text-faint focus:border-accent focus:outline-none"
            />
            <div className="hud-label pt-1">or load a profile</div>
            <PersonaChips
              personas={personas}
              selected={persona}
              onSelect={(id) => {
                setPersona(id);
                if (id) setText("");
              }}
            />
          </section>

          {/* 02: where */}
          <section className="space-y-3">
            <div className="hud-label">02 · Route</div>
            <PlaceSearch
              label="From"
              placeholder="e.g. Jayanagar"
              value={start}
              onChange={setStart}
              locate
              onFocusInput={() => sheet.setSnap("full")}
            />
            <PlaceSearch
              label="To"
              placeholder="e.g. Hebbal"
              value={end}
              onChange={setEnd}
              onFocusInput={() => sheet.setSnap("full")}
            />
            <button
              type="button"
              onClick={handleCompare}
              disabled={busy}
              className="w-full rounded-lg bg-accent py-3 font-mono text-xs font-semibold uppercase tracking-[0.18em] text-on-accent transition hover:brightness-110 disabled:opacity-60"
            >
              {status === "parsing"
                ? "▸ Parsing intent…"
                : status === "routing"
                  ? "▸ Scoring routes…"
                  : "Compare routes"}
            </button>
            {error && (
              <p className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger">
                {error}
              </p>
            )}
          </section>

          {parsed && text.trim() === parsedFor && <IntentSummary parsed={parsed} />}

          {/* 03: results */}
          {result && (
            <section ref={resultsRef} className="scroll-mt-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="hud-label">03 · Analysis</span>
                <span className="readout text-[10px] uppercase tracking-[0.12em] text-muted">
                  Scored for {formatDeparture(result.departure)}
                </span>
              </div>
              {result.same_route && (
                <p className="text-xs text-muted">
                  No safer route within 30% extra time - the fastest is also the safest.
                </p>
              )}
              {cards.map(({ id, label, extra }) => {
                const route = routeById(id);
                return route ? (
                  <div key={label} className="space-y-3">
                    <RouteCard
                      route={route}
                      label={label}
                      extraMinutes={extra}
                      mode={result.travel_mode}
                      selected={selectedId === id}
                      onSelect={() => setSelectedId(id)}
                    />
                    {/* stops belong to the selected route, so they sit right under its card */}
                    {selectedId === id && (
                      <StopsPanel
                        route={route}
                        choice={stopChoice}
                        onChange={(choice) => setStopChoices((all) => ({ ...all, [id]: choice }))}
                      />
                    )}
                  </div>
                ) : null;
              })}
              {selected && (
                <NavigateButton
                  route={selected}
                  label={selectedLabel}
                  mode={result.travel_mode}
                  stops={handoffStops}
                />
              )}
              {others.length > 0 && (
                <div>
                  <div className="hud-label mb-2">Other options</div>
                  <div className="flex flex-wrap gap-2">
                    {others.map((r) => (
                      <button
                        key={r.id}
                        type="button"
                        onClick={() => setSelectedId(r.id)}
                        className={`readout rounded-md border px-2.5 py-1 text-xs transition ${
                          selectedId === r.id
                            ? "border-accent text-accent"
                            : "border-line text-muted hover:border-line-strong hover:text-fg"
                        }`}
                      >
                        {Math.round(r.score)}/100 · {formatMinutes(r.minutes)}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </section>
          )}
        </div>
      </aside>

      <section className="absolute inset-0 md:relative md:inset-auto md:h-full md:flex-1">
        <RouteMap
          routes={result?.routes ?? []}
          fastestId={result?.fastest_id ?? null}
          safestId={result?.safest_id ?? null}
          selectedId={selectedId}
          onSelectRoute={setSelectedId}
          start={start}
          end={end}
          theme={theme}
          stops={mapStops}
        />
        <div className="absolute left-3 top-[max(0.75rem,env(safe-area-inset-top))] z-10">
          <ThemeToggle mode={mode} theme={theme} onChange={setMode} />
        </div>
      </section>
    </main>
  );
}
