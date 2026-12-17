/**
 * Phase 6.6/6.7 - hand the chosen route to Google Maps for turn-by-turn voice navigation.
 *
 * Google picks its own way between two points, so we pin it to OUR route with waypoints:
 *   1. the planned stops (fuel, cafe, ...) - real places, so Google shows their names
 *   2. extra checkpoints on our route line, placed in the biggest gaps between stops
 * Google Maps URLs allow at most 3 waypoints on mobile browsers and 9 elsewhere, so Google
 * can still drift between them; the safety analysis itself stays in RouteWise.
 * Docs: https://developers.google.com/maps/documentation/urls/get-started#directions-action
 */

type LonLat = number[]; // GeoJSON order: [lon, lat]

export const MAX_WAYPOINTS_MOBILE = 3;
export const MAX_WAYPOINTS_DESKTOP = 9;
const KM_PER_CHECKPOINT = 2;  // short trips need fewer pins

/** Our travel modes -> Google's `travelmode` values. */
const GOOGLE_MODE: Record<string, string> = {
  two_wheeler: "two-wheeler", // supported in India; Google ignores it where it isn't
  driving: "driving",
  cycling: "bicycling",
  walking: "walking",
};

/** Straight-line distance in metres (haversine) - plenty accurate for spacing waypoints. */
function metres(a: LonLat, b: LonLat): number {
  const rad = Math.PI / 180;
  const dLat = (b[1] - a[1]) * rad;
  const dLon = (b[0] - a[0]) * rad;
  const h = Math.sin(dLat / 2) ** 2
    + Math.cos(a[1] * rad) * Math.cos(b[1] * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * 6_371_000 * Math.asin(Math.sqrt(h));
}

/** Distance from the start to every vertex of the line, in metres. */
function cumulativeMetres(coords: LonLat[]): number[] {
  const out = [0];
  for (let i = 1; i < coords.length; i++) out.push(out[i - 1] + metres(coords[i - 1], coords[i]));
  return out;
}

/** Length of the line in metres. */
export function lineLength(coords: LonLat[]): number {
  const c = cumulativeMetres(coords);
  return c[c.length - 1] ?? 0;
}

/** The point `distance` metres along the line (clamped to its ends). */
export function pointAlong(coords: LonLat[], distance: number, cumulative = cumulativeMetres(coords)): LonLat {
  if (distance <= 0) return coords[0];
  let seg = 1;
  while (seg < coords.length - 1 && cumulative[seg] < distance) seg++;
  const [a, b] = [coords[seg - 1], coords[seg]];
  const span = cumulative[seg] - cumulative[seg - 1];
  const t = span > 0 ? Math.min(1, (distance - cumulative[seg - 1]) / span) : 0;
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
}

/**
 * `count` points spread evenly (by distance) along the line, excluding both ends.
 * For count = 3 they sit at 25%, 50% and 75% of the route.
 */
export function evenlySpacedPoints(coords: LonLat[], count: number): LonLat[] {
  if (coords.length < 2 || count <= 0) return [];
  const cumulative = cumulativeMetres(coords);
  const total = cumulative[cumulative.length - 1];
  if (total === 0) return [];
  return Array.from({ length: count }, (_, k) =>
    pointAlong(coords, (total * (k + 1)) / (count + 1), cumulative));
}

/**
 * Where to put `count` checkpoints given fixed stops: each one goes in the middle of the
 * biggest remaining gap (start, stops..., end), so the route stays pinned everywhere.
 * Returns distances along the route.
 */
export function checkpointDistances(total: number, stopsAlong: number[], count: number): number[] {
  const marks = [0, ...stopsAlong.filter((d) => d > 0 && d < total), total].sort((a, b) => a - b);
  const added: number[] = [];
  for (let k = 0; k < count; k++) {
    let best = 0;
    for (let i = 1; i < marks.length; i++) {
      if (marks[i] - marks[i - 1] > marks[best + 1] - marks[best]) best = i - 1;
    }
    const mid = (marks[best] + marks[best + 1]) / 2;
    marks.splice(best + 1, 0, mid);
    added.push(mid);
  }
  return added;
}

/** "lat,lon" with 5 decimals (~1 m), the order Google expects. */
const latLon = (p: LonLat) => `${p[1].toFixed(5)},${p[0].toFixed(5)}`;

export type HandoffStop = { lat: number; lon: number; along_m: number };

export type HandoffOptions = {
  mode: string;              // our travel mode, e.g. "two_wheeler"
  mobile: boolean;           // mobile browsers allow fewer waypoints
  stops?: HandoffStop[];     // planned stops, any order
};

/** Google Maps directions URL that follows `coords` ([lon, lat] pairs, start -> end). */
export function googleMapsUrl(coords: LonLat[], { mode, mobile, stops = [] }: HandoffOptions): string {
  const cumulative = cumulativeMetres(coords);
  const total = cumulative[cumulative.length - 1] ?? 0;
  const limit = mobile ? MAX_WAYPOINTS_MOBILE : MAX_WAYPOINTS_DESKTOP;

  // Stops come first (they're why you're going); if there are more than Google allows,
  // keep the earliest ones.
  const kept = [...stops].sort((a, b) => a.along_m - b.along_m).slice(0, limit);
  const wanted = Math.min(limit, Math.max(1, Math.round(total / 1000 / KM_PER_CHECKPOINT)));
  const extra = Math.max(0, wanted - kept.length);

  const waypoints: { along: number; point: LonLat }[] = [
    ...kept.map((s) => ({ along: s.along_m, point: [s.lon, s.lat] })),
    ...checkpointDistances(total, kept.map((s) => s.along_m), extra)
      .map((d) => ({ along: d, point: pointAlong(coords, d, cumulative) })),
  ].sort((a, b) => a.along - b.along);

  const params = new URLSearchParams({ api: "1" });
  // Always pin the start to OUR route's start. Leaving it out makes Google use its own idea
  // of "your location" (on a laptop that's a rough Wi-Fi/IP guess, often km away), which
  // adds an extra leg. When you really are at the start, Google still goes straight into
  // turn-by-turn navigation ("origin close to the user's current location").
  params.set("origin", latLon(coords[0]));
  params.set("destination", latLon(coords[coords.length - 1]));
  params.set("travelmode", GOOGLE_MODE[mode] ?? "driving");
  if (waypoints.length > 0) params.set("waypoints", waypoints.map((w) => latLon(w.point)).join("|"));
  params.set("dir_action", "navigate");
  return `https://www.google.com/maps/dir/?${params.toString()}`; // URLSearchParams encodes , and |
}
