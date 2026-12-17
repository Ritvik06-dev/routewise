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

// Map and pin colours are theme-dependent: see MAP_PALETTE in src/lib/theme.ts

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
