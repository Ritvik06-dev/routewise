"use client";

import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import type { FeatureCollection, LineString, Point } from "geojson";
import type { Place, RouteOut } from "@/lib/api";
import { PIN_HEX, ROUTE_COLORS } from "@/lib/format";

// MapLibre parses map tiles in a background Web Worker. It looks for the worker file next to
// its own code, but Next.js bundles that code elsewhere, so we serve the worker from /public
// (copied there by `npm run copy-map-worker`, which runs automatically before dev/build).
maplibregl.setWorkerUrl("/maplibre-gl-worker.mjs");

// Free OpenStreetMap vector tiles, no API key. Attribution is added by the style.
const STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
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
};

const lineOf = (r: RouteOut) => r.geometry as unknown as LineString;

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

export default function RouteMap({
  routes, fastestId, safestId, selectedId, onSelectRoute, start, end,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [loaded, setLoaded] = useState(false);
  const onSelectRef = useRef(onSelectRoute);

  useEffect(() => {
    onSelectRef.current = onSelectRoute;
  }, [onSelectRoute]);

  // 1. Create the map once, with empty route + pin layers.
  useEffect(() => {
    if (!containerRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: STYLE_URL,
      center: BANGALORE,
      zoom: 11,
    });
    map.addControl(new maplibregl.NavigationControl(), "top-right");

    map.on("load", () => {
      map.addSource("routes", { type: "geojson", data: EMPTY });
      map.addSource("pins", { type: "geojson", data: EMPTY });

      map.addLayer({
        id: "routes-casing",
        type: "line",
        source: "routes",
        layout: { "line-join": "round", "line-cap": "round", "line-sort-key": ["get", "sort"] },
        paint: { "line-color": "#ffffff", "line-width": ["case", ["get", "selected"], 11, 7] },
      });
      map.addLayer({
        id: "routes-line",
        type: "line",
        source: "routes",
        layout: { "line-join": "round", "line-cap": "round", "line-sort-key": ["get", "sort"] },
        paint: {
          "line-color": ["get", "color"],
          "line-width": ["case", ["get", "selected"], 6, 4],
          "line-opacity": ["case", ["get", "selected"], 1, 0.55],
        },
      });
      map.addLayer({
        id: "pins",
        type: "circle",
        source: "pins",
        paint: {
          "circle-radius": 5,
          "circle-color": ["get", "color"],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1.5,
          "circle-opacity": ["case", ["get", "is_open"], 1, 0.3],
          "circle-stroke-opacity": ["case", ["get", "is_open"], 1, 0.3],
        },
      });

      map.on("click", "routes-line", (e) => {
        const id = e.features?.[0]?.properties?.id;
        if (typeof id === "number") onSelectRef.current(id);
      });
      map.on("click", "pins", (e) => {
        const f = e.features?.[0];
        if (!f || f.geometry.type !== "Point") return;
        const p = f.properties as Record<string, string | boolean>;
        const status = p.is_open ? "Open when you pass" : "Closed when you pass";
        const source = p.hours_source === "assumed" ? " (assumed hours)" : "";
        new maplibregl.Popup({ offset: 8 })
          .setLngLat(f.geometry.coordinates as [number, number])
          .setHTML(
            `<strong>${escapeHtml(String(p.name || p.subtype || p.category))}</strong><br/>` +
              `<span>${escapeHtml(String(p.category).replace("_", " "))}</span><br/>` +
              `<span>${status}${source}</span>`,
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

  // 2. Redraw routes + pins whenever the result or the selected route changes.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loaded) return;

    const colorOf = (id: number) =>
      id === safestId ? ROUTE_COLORS.safest : id === fastestId ? ROUTE_COLORS.fastest : ROUTE_COLORS.other;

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
          color: PIN_HEX[p.color] ?? PIN_HEX.green,
        },
        geometry: { type: "Point", coordinates: [p.lon, p.lat] },
      })),
    };

    (map.getSource("routes") as maplibregl.GeoJSONSource).setData(lines);
    (map.getSource("pins") as maplibregl.GeoJSONSource).setData(pins);
  }, [loaded, routes, selectedId, fastestId, safestId]);

  // 3. Zoom to fit whenever a new set of routes arrives.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loaded || routes.length === 0) return;
    const bounds = new maplibregl.LngLatBounds();
    for (const r of routes) {
      for (const c of lineOf(r).coordinates) bounds.extend(c as [number, number]);
    }
    map.fitBounds(bounds, { padding: 60, duration: 800 });
  }, [loaded, routes]);

  // 4. Start (dark) and destination (red) markers.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const markers: maplibregl.Marker[] = [];
    if (start) markers.push(new maplibregl.Marker({ color: "#0f172a" }).setLngLat([start.lon, start.lat]).addTo(map));
    if (end) markers.push(new maplibregl.Marker({ color: "#dc2626" }).setLngLat([end.lon, end.lat]).addTo(map));
    return () => markers.forEach((m) => m.remove());
  }, [start, end]);

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />
      <div className="absolute bottom-8 left-3 rounded-lg bg-white/90 px-3 py-2 text-xs text-slate-700 shadow">
        {[
          ["red", "Medical"],
          ["blue", "CCTV"],
          ["yellow", "Fuel / charging"],
          ["green", "Open places"],
        ].map(([color, label]) => (
          <div key={color} className="flex items-center gap-2">
            <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: PIN_HEX[color] }} />
            {label}
          </div>
        ))}
        <div className="mt-1 text-slate-400">Faded = closed when you pass</div>
      </div>
    </div>
  );
}
