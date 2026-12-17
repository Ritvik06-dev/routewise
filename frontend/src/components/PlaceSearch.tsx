"use client";

import { useEffect, useState } from "react";
import { errorMessage, geocode, type Place } from "@/lib/api";

type Props = {
  label: string;
  placeholder?: string;
  value: Place | null;
  onChange: (place: Place | null) => void;
};

/** Search box with Bangalore-only suggestions from /geocode (debounced). */
export default function PlaceSearch({ label, placeholder, value, onChange }: Props) {
  const [query, setQuery] = useState(value?.name ?? "");
  const [results, setResults] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searchedFor, setSearchedFor] = useState(""); // last query that came back

  useEffect(() => {
    const q = query.trim();
    if (value || q.length < 3) return; // already picked, or too short to search
    // wait until the user stops typing for 350 ms - saves geocoding credits
    const timer = setTimeout(async () => {
      try {
        setResults(await geocode(q));
        setSearchedFor(q);
        setError(null);
      } catch (e) {
        setResults([]);
        setSearchedFor(q);
        setError(errorMessage(e));
      }
    }, 350);
    return () => clearTimeout(timer);
  }, [query, value]);

  const q = query.trim();
  const searching = open && !value && q.length >= 3 && searchedFor !== q;
  const showList = open && !value && q.length >= 3 && results.length > 0 && !searching;
  const noMatches = open && !value && q.length >= 3 && searchedFor === q && results.length === 0 && !error;

  return (
    <div className="relative">
      <label className="hud-label mb-1.5 block">{label}</label>
      <input
        value={query}
        placeholder={placeholder}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
          if (value) onChange(null);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        className="w-full rounded-lg border border-line bg-surface-2 px-3 py-2.5 pr-9 text-sm text-fg placeholder:text-faint focus:border-accent focus:outline-none"
      />
      {value && (
        <span className="absolute right-3 top-[33px] font-mono text-xs text-accent" title="Location locked">
          ◉
        </span>
      )}
      {showList && (
        <ul className="hud-scroll absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-lg border border-line-strong bg-surface shadow-xl">
          {results.map((p) => (
            <li key={`${p.lat},${p.lon}`}>
              <button
                type="button"
                // mousedown fires before the input's blur, so the click isn't lost
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  onChange(p);
                  setQuery(p.name);
                  setOpen(false);
                }}
                className="w-full border-b border-line px-3 py-2 text-left text-sm text-fg last:border-b-0 hover:bg-surface-2"
              >
                {p.name}
                <span className="readout ml-2 text-[10px] text-faint">
                  {p.lat.toFixed(3)}, {p.lon.toFixed(3)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {searching && <p className="hud-label mt-1.5">Searching…</p>}
      {noMatches && (
        <p className="mt-1.5 text-xs text-warn">
          No places found in Bangalore - try a nearby landmark or the area name.
        </p>
      )}
      {error && <p className="mt-1.5 text-xs text-danger">{error}</p>}
    </div>
  );
}
