/** Small display helpers shared by the components. */

export const FACTOR_LABELS: Record<string, string> = {
  main_road: "Main roads",
  open_places: "Open places on the way",
  dark_gap: "No long empty stretches",
  lighting: "Street lighting",
  surveillance: "CCTV cameras",
  essentials: "Your essentials",
  transit: "Transit nearby",
};

export const PERSONA_LABELS: Record<string, string> = {
  delivery_rider: "Delivery rider",
  student: "Student",
  tourist: "Tourist",
  ev_driver: "EV driver",
  general: "Commuter",
};

export const MODE_LABELS: Record<string, string> = {
  two_wheeler: "two-wheeler",
  driving: "car",
  cycling: "cycle",
  walking: "on foot",
};

/** Pin colours from the original spec (API sends the colour name). */
export const PIN_HEX: Record<string, string> = {
  red: "#dc2626",    // medical
  blue: "#2563eb",   // CCTV
  yellow: "#eab308", // fuel / charging
  green: "#16a34a",  // open shops, food, ATMs, police, transit
};

export const ROUTE_COLORS = {
  safest: "#059669",
  fastest: "#475569",
  other: "#94a3b8",
};

export const formatMinutes = (m: number) => `${Math.round(m)} min`;
export const formatKm = (meters: number) => `${(meters / 1000).toFixed(1)} km`;
export const formatMeters = (m: number) =>
  m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${Math.round(m)} m`;
export const formatPercent = (x: number) => `${Math.round(x * 100)}%`;

export function formatDeparture(iso: string): string {
  return new Date(iso).toLocaleString("en-IN", {
    weekday: "short", hour: "numeric", minute: "2-digit",
  });
}
