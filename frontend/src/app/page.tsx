"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import {
  compareRoutes, errorMessage, getPersonas, parseIntent,
  type CompareResponse, type ParseResponse, type PersonaOut, type Place,
} from "@/lib/api";
import { formatDeparture } from "@/lib/format";
import IntentSummary from "@/components/IntentSummary";
import PersonaChips from "@/components/PersonaChips";
import PlaceSearch from "@/components/PlaceSearch";
import RouteCard, { type RouteLabel } from "@/components/RouteCard";

// MapLibre needs the browser (window, WebGL), so the map is never rendered on the server.
const RouteMap = dynamic(() => import("@/components/RouteMap"), {
  ssr: false,
  loading: () => <div className="h-full w-full animate-pulse bg-slate-100" />,
});

type Status = "idle" | "parsing" | "routing";

export default function Home() {
  const [personas, setPersonas] = useState<PersonaOut[]>([]);
  const [text, setText] = useState("");
  const [persona, setPersona] = useState<string | null>(null);
  const [start, setStart] = useState<Place | null>(null);
  const [end, setEnd] = useState<Place | null>(null);
  const [parsed, setParsed] = useState<ParseResponse | null>(null);
  const [parsedFor, setParsedFor] = useState("");
  const [result, setResult] = useState<CompareResponse | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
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
      setSelectedId(res.safest_id);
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
          { id: result.fastest_id, label: "Fastest" },
          { id: result.safest_id, label: "Safest", extra: result.extra_minutes },
        ];
  const others = result?.routes.filter(
    (r) => r.id !== result.fastest_id && r.id !== result.safest_id,
  ) ?? [];

  return (
    <main className="flex h-screen flex-col md:flex-row">
      <aside className="w-full shrink-0 space-y-5 overflow-y-auto border-r border-slate-200 bg-white p-5 md:w-[420px]">
        <header>
          <div className="text-sm font-semibold tracking-wide text-emerald-700">RouteWise</div>
          <p className="text-xs text-slate-500">
            Don&apos;t just find the fastest route, build your own definition of a safe route.
          </p>
        </header>

        <section className="space-y-3">
          <h1 className="text-2xl font-semibold leading-tight text-slate-900">
            What does <span className="text-emerald-600">SAFETY</span> mean to you?
          </h1>
          <textarea
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              if (e.target.value) setPersona(null);
            }}
            rows={3}
            placeholder="e.g. I deliver for Swiggy at night on my scooter, I need petrol pumps and puncture shops on the way"
            className="w-full resize-none rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
          />
          <div>
            <div className="mb-1.5 text-xs text-slate-500">or pick a persona</div>
            <PersonaChips
              personas={personas}
              selected={persona}
              onSelect={(id) => {
                setPersona(id);
                if (id) setText("");
              }}
            />
          </div>
        </section>

        <section className="space-y-3">
          <PlaceSearch label="From" placeholder="e.g. Jayanagar" value={start} onChange={setStart} />
          <PlaceSearch label="To" placeholder="e.g. Hebbal" value={end} onChange={setEnd} />
        </section>

        <button
          type="button"
          onClick={handleCompare}
          disabled={status !== "idle"}
          className="w-full rounded-lg bg-emerald-600 py-2.5 text-sm font-medium text-white transition hover:bg-emerald-700 disabled:opacity-60"
        >
          {status === "parsing"
            ? "Understanding your needs..."
            : status === "routing"
              ? "Scoring routes..."
              : "Compare routes"}
        </button>

        {error && (
          <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
        )}

        {parsed && text.trim() === parsedFor && <IntentSummary parsed={parsed} />}

        {result && (
          <section className="space-y-3">
            <div className="text-xs text-slate-500">
              Scored for {formatDeparture(result.departure)}
              {result.same_route && " · no safer route within 30% extra time"}
            </div>
            {cards.map(({ id, label, extra }) => {
              const route = routeById(id);
              return route ? (
                <RouteCard
                  key={label}
                  route={route}
                  label={label}
                  extraMinutes={extra}
                  selected={selectedId === id}
                  onSelect={() => setSelectedId(id)}
                />
              ) : null;
            })}
            {others.length > 0 && (
              <div className="text-xs text-slate-500">
                Other options:{" "}
                {others.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => setSelectedId(r.id)}
                    className={`mr-2 underline ${selectedId === r.id ? "text-slate-900" : ""}`}
                  >
                    {Math.round(r.score)}/100 · {Math.round(r.minutes)} min
                  </button>
                ))}
              </div>
            )}
          </section>
        )}
      </aside>

      <section className="relative min-h-[55vh] flex-1">
        <RouteMap
          routes={result?.routes ?? []}
          fastestId={result?.fastest_id ?? null}
          safestId={result?.safest_id ?? null}
          selectedId={selectedId}
          onSelectRoute={setSelectedId}
          start={start}
          end={end}
        />
      </section>
    </main>
  );
}
