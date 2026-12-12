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

  useEffect(() => {
    const q = query.trim();
    if (value || q.length < 3) return; // already picked, or too short to search
    // wait until the user stops typing for 350 ms - saves geocoding credits
    const timer = setTimeout(async () => {
      try {
        setResults(await geocode(q));
        setError(null);
      } catch (e) {
        setError(errorMessage(e));
      }
    }, 350);
    return () => clearTimeout(timer);
  }, [query, value]);

  const showList = open && !value && query.trim().length >= 3 && results.length > 0;

  return (
    <div className="relative">
      <label className="mb-1 block text-xs font-medium text-slate-500">{label}</label>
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
        className="w-full rounded-lg border border-slate-300 px-3 py-2 pr-8 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
      />
      {value && <span className="absolute right-3 top-[30px] text-sm text-emerald-600">✓</span>}
      {showList && (
        <ul className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded-lg border border-slate-200 bg-white shadow-lg">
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
                className="w-full px-3 py-2 text-left text-sm hover:bg-slate-50"
              >
                {p.name}
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
    </div>
  );
}
