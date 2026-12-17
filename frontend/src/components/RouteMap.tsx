"use client";

import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import type { FeatureCollection, LineString, Point } from "geojson";
import type { Place, RouteOut } from "@/lib/api";
import {
  MAP_PALETTE, MAP_STYLE, type MapPalette, type PinColor, type ResolvedTheme,
} from "@/lib/theme";

// MapLibre parses map tiles in a background Web Worker. It looks for the worker file next to
// its own code, but Next.js bundles that code elsewhere, so we serve the worker from /public
// (copied there by `npm run copy-map-worker`, which runs automatically before dev/build).
maplibregl.setWorkerUrl("/maplibre-gl-worker.mjs");

const BANGALORE: [number, number] = [77.5946, 12.9716];
const EMPTY: FeatureCollection = { type: "FeatureCollection", features: [] };

type Props = {
  routes: RouteOut[];
  fastestId: number | null;
  safestId: number | null;
  selectedId: number | null;
  onSelectRoute: (id: number) => void;
  start: Place | null;
  end: Place | null;
  theme: ResolvedTheme;
  stops?: { lat: number; lon: number; number: number; icon: string; title: string }[];
};

const lineOf = (r: RouteOut) => r.geometry as unknown as LineString;

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

/**
 * Our route + pin layers. A style swap (day <-> night) removes them, so this runs on the
 * first load AND after every swap, using the latest data and the new theme's colours.
 */
function addOverlay(map: maplibregl.Map, palette: MapPalette,
                    lines: FeatureCollection, pins: FeatureCollection) {
  if (map.getSource("routes")) return;
  map.addSource("routes", { type: "geojson", data: lines });
  map.addSource("pins", { type: "geojson", data: pins });

  map.addLayer({
    id: "routes-casing",
    type: "line",
    source: "routes",
    layout: { "line-join": "round", "line-cap": "round", "line-sort-key": ["get", "sort"] },
    paint: { "line-color": palette.casing, "line-width": ["case", ["get", "selected"], 10, 7] },
  });
  map.addLayer({
    id: "routes-glow",               // HUD glow under the selected route only
    type: "line",
    source: "routes",
    filter: ["==", ["get", "selected"], true],
    layout: { "line-join": "round", "line-cap": "round" },
    paint: {
      "line-color": ["get", "color"],
      "line-width": 16,
      "line-blur": 10,
      "line-opacity": palette.glowOpacity,
    },
  });
  map.addLayer({
    id: "routes-line",
    type: "line",
    source: "routes",
    layout: { "line-join": "round", "line-cap": "round", "line-sort-key": ["get", "sort"] },
    paint: {
      "line-color": ["get", "color"],
      "line-width": ["case", ["get", "selected"], 5, 3.5],
      "line-opacity": ["case", ["get", "selected"], 1, 0.7],
    },
  });
  map.addLayer({
    id: "pins",
    type: "circle",
    source: "pins",
    paint: {
      "circle-radius": 4.5,
      "circle-color": ["get", "color"],
      "circle-stroke-color": palette.casing,
      "circle-stroke-width": 1.5,
      "circle-opacity": ["case", ["get", "is_open"], 1, 0.3],
      "circle-stroke-opacity": ["case", ["get", "is_open"], 1, 0.3],
    },
  });
}

export default function RouteMap({
  routes, fastestId, safestId, selectedId, onSelectRoute, start, end, theme, stops = [],
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [loaded, setLoaded] = useState(false);
  const overlayReady = useRef(false);            // our sources/layers exist in the current style
  const styleTheme = useRef<ResolvedTheme>(theme); // theme of the style currently loaded
  const latest = useRef<{ lines: FeatureCollection; pins: FeatureCollection }>({
    lines: EMPTY, pins: EMPTY,
  });
  const onSelectRef = useRef(onSelectRoute);

  useEffect(() => {
    onSelectRef.current = onSelectRoute;
  }, [onSelectRoute]);

  // 1. Create the map once, in the theme current at mount.
  useEffect(() => {
    if (!containerRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: MAP_STYLE[styleTheme.current],
      center: BANGALORE,
      zoom: 11,
      attributionControl: false,
    });
    // On phones the bottom sheet covers the bottom edge, so the map credits go top-right.
    const mobile = window.matchMedia("(max-width: 767px)").matches;
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(new maplibregl.AttributionControl({ compact: true }),
      mobile ? "top-right" : "bottom-right");

    map.on("load", () => {
      addOverlay(map, MAP_PALETTE[styleTheme.current], latest.current.lines, latest.current.pins);
      overlayReady.current = true;

      // Layer-scoped listeners belong to the map, so they keep working after style swaps.
      map.on("click", "routes-line", (e) => {
        const id = e.features?.[0]?.properties?.id;
        if (typeof id === "number") onSelectRef.current(id);
      });
      map.on("click", "pins", (e) => {
        const f = e.features?.[0];
        if (!f || f.geometry.type !== "Point") return;
        const p = f.properties as Record<string, string | boolean>;
        const status = p.is_open
          ? `<span class="rw-popup-open">Open when you pass</span>`
          : `<span class="rw-popup-closed">Closed when you pass</span>`;
        const assumed = p.hours_source === "assumed" ? " · assumed hours" : "";
        new maplibregl.Popup({ offset: 8 })
          .setLngLat(f.geometry.coordinates as [number, number])
          .setHTML(
            `<div class="rw-popup-title">${escapeHtml(String(p.name || p.subtype || p.category))}</div>` +
              `<div class="rw-popup-meta">${escapeHtml(String(p.category).replace("_", " "))}</div>` +
              `<div class="rw-popup-meta">${status}${assumed}</div>`,
          )
          .addTo(map);
      });
      for (const layer of ["routes-line", "pins"]) {
        map.on("mouseenter", layer, () => (map.getCanvas().style.cursor = "pointer"));
        map.on("mouseleave", layer, () => (map.getCanvas().style.cursor = ""));
      }
      setLoaded(true);
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // 2. Day <-> night: swap only the tile style. setStyle keeps the camera (centre, zoom,
  //    bearing); our overlay is re-added on "style.load" with the latest data.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loaded || styleTheme.current === theme) return;
    styleTheme.current = theme;
    overlayReady.current = false;
    map.setStyle(MAP_STYLE[theme], { diff: false });
    map.once("style.load", () => {
      if (styleTheme.current !== theme) return; // user toggled again before this loaded
      addOverlay(map, MAP_PALETTE[theme], latest.current.lines, latest.current.pins);
      overlayReady.current = true;
    });
  }, [theme, loaded]);

  // 3. Route + pin data (recomputed when the result, selection or theme changes).
  useEffect(() => {
    const palette = MAP_PALETTE[theme];
    const colorOf = (id: number) =>
      id === safestId ? palette.routeSafest : id === fastestId ? palette.routeFastest : palette.routeOther;

    const lines: FeatureCollection<LineString> = {
      type: "FeatureCollection",
      features: routes.map((r) => ({
        type: "Feature",
        properties: {
          id: r.id,
          color: colorOf(r.id),
          selected: r.id === selectedId,
          // draw the selected route on top, then fastest/safest, then the rest
          sort: r.id === selectedId ? 2 : r.id === safestId || r.id === fastestId ? 1 : 0,
        },
        geometry: lineOf(r),
      })),
    };

    const selected = routes.find((r) => r.id === selectedId);
    const pins: FeatureCollection<Point> = {
      type: "FeatureCollection",
      features: (selected?.pins ?? []).map((p) => ({
        type: "Feature",
        properties: {
          name: p.name ?? "",
          subtype: p.subtype ?? "",
          category: p.category,
          is_open: p.is_open,
          hours_source: p.hours_source,
          color: palette.pins[p.color as PinColor] ?? palette.pins.green,
        },
        geometry: { type: "Point", coordinates: [p.lon, p.lat] },
      })),
    };

    latest.current = { lines, pins };
    const map = mapRef.current;
    if (!map || !overlayReady.current) return; // the style.load handler will add them
    (map.getSource("routes") as maplibregl.GeoJSONSource | undefined)?.setData(lines);
    (map.getSource("pins") as maplibregl.GeoJSONSource | undefined)?.setData(pins);
  }, [loaded, routes, selectedId, fastestId, safestId, theme]);

  // 4. Zoom to fit whenever a new set of routes arrives (not on theme changes).
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loaded || routes.length === 0) return;
    const bounds = new maplibregl.LngLatBounds();
    for (const r of routes) {
      for (const c of lineOf(r).coordinates) bounds.extend(c as [number, number]);
    }
    // on phones, keep the routes above the half-open bottom sheet
    const mobile = window.matchMedia("(max-width: 767px)").matches;
    const padding = mobile
      ? { top: 70, left: 30, right: 30, bottom: Math.round(window.innerHeight * 0.52) + 24 }
      : 70;
    map.fitBounds(bounds, { padding, duration: 800 });
  }, [loaded, routes]);

  // 5. Start and destination markers, coloured for the theme.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const palette = MAP_PALETTE[theme];
    const markers: maplibregl.Marker[] = [];
    if (start) {
      markers.push(new maplibregl.Marker({ color: palette.startMarker })
        .setLngLat([start.lon, start.lat]).addTo(map));
    }
    if (end) {
      markers.push(new maplibregl.Marker({ color: palette.endMarker })
        .setLngLat([end.lon, end.lat]).addTo(map));
    }
    return () => markers.forEach((m) => m.remove());
  }, [start, end, theme]);

  // 6. Planned stops (Phase 6.7): numbered badges with the category icon.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const markers = stops.map((s) => {
      const el = document.createElement("div");
      el.className = "rw-stop";
      el.title = `${s.number}. ${s.title}`;
      el.innerHTML = `<span class="rw-stop-n">${s.number}</span><span aria-hidden>${s.icon}</span>`;
      return new maplibregl.Marker({ element: el, anchor: "bottom" })
        .setLngLat([s.lon, s.lat]).addTo(map);
    });
    return () => markers.forEach((m) => m.remove());
  }, [stops]);

  const palette = MAP_PALETTE[theme];
  const legend: [PinColor, string][] = [
    ["red", "Medical"],
    ["blue", "CCTV"],
    ["yellow", "Fuel / charging"],
    ["green", "Open places"],
  ];

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />

      <div className="absolute bottom-8 left-3 hidden rounded-lg border border-line bg-surface p-3 shadow-lg md:block">
        <div className="hud-label mb-2">Route</div>
        <div className="space-y-1 font-mono text-[11px] text-muted">
          <div className="flex items-center gap-2">
            <span className="h-[3px] w-5 rounded-full" style={{ background: palette.routeSafest }} />
            Safest
          </div>
          <div className="flex items-center gap-2">
            <span className="h-[3px] w-5 rounded-full" style={{ background: palette.routeFastest }} />
            Fastest
          </div>
        </div>
        <div className="hud-label mb-2 mt-3">Along the route</div>
        <div className="space-y-1 font-mono text-[11px] text-muted">
          {legend.map(([color, label]) => (
            <div key={color} className="flex items-center gap-2">
              <span className="inline-block h-2 w-2 rounded-full" style={{ background: palette.pins[color] }} />
              {label}
            </div>
          ))}
        </div>
        <div className="mt-2 font-mono text-[10px] text-faint">Faded = closed when you pass</div>
      </div>
    </div>
  );
}
