"use client";

import { useEffect, useState } from "react";
import { BANGALORE_BOUNDS, errorMessage, geocode, type Place } from "@/lib/api";

type Props = {
  label: string;
  placeholder?: string;
  value: Place | null;
  onChange: (place: Place | null) => void;
  locate?: boolean;            // show "Use my location" (for the start point)
  onFocusInput?: () => void;   // e.g. expand the mobile sheet so the keyboard doesn't hide results
};

/** Search box with Bangalore-only suggestions from /geocode (debounced). */
export default function PlaceSearch({
  label, placeholder, value, onChange, locate, onFocusInput,
}: Props) {
  const [query, setQuery] = useState(value?.name ?? "");
  const [results, setResults] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searchedFor, setSearchedFor] = useState(""); // last query that came back
  const [locating, setLocating] = useState(false);

  function locateMe() {
    if (!("geolocation" in navigator)) {
      setError("Location isn't available in this browser.");
      return;
    }
    setLocating(true);
    setError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocating(false);
        const { latitude: lat, longitude: lon } = pos.coords;
        const b = BANGALORE_BOUNDS;
        if (lat < b.south || lat > b.north || lon < b.west || lon > b.east) {
          setError("You seem to be outside Bangalore - RouteWise only covers Bengaluru for now.");
          return;
        }
        const here: Place = { name: "Current location", lat, lon };
        onChange(here);
        setQuery(here.name);
        setOpen(false);
      },
      (err) => {
        setLocating(false);
        setError(err.code === err.PERMISSION_DENIED
          ? "Location permission was denied - allow it in your browser settings."
          : "Couldn't get your location - try again or type a place.");
      },
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 },
    );
  }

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
      <div className="mb-1.5 flex items-center justify-between">
        <label className="hud-label">{label}</label>
        {locate && (
          <button
            type="button"
            onClick={locateMe}
            disabled={locating}
            className="hud-label text-accent transition hover:brightness-125 disabled:opacity-60"
          >
            {locating ? "Locating…" : "◎ Use my location"}
          </button>
        )}
      </div>
      <input
        value={query}
        placeholder={placeholder}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
          if (value) onChange(null);
        }}
        onFocus={() => {
          setOpen(true);
          onFocusInput?.();
        }}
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
