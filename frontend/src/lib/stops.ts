/**
 * Phase 6.7 - planned stops. The backend sends, per essential (fuel, food, ...), the best
 * open places on each route (best first). The user can swap to an alternative or drop a
 * stop; this file turns those choices into the numbered list the UI and Google Maps use.
 */
import type { RouteOut, StopOption } from "./api";

export const STOP_META: Record<string, { icon: string; noun: string }> = {
  fuel: { icon: "⛽", noun: "fuel station" },
  ev_charging: { icon: "🔌", noun: "charging point" },
  food: { icon: "☕", noun: "café or eatery" },
  atm: { icon: "🏧", noun: "ATM" },
  pharmacy: { icon: "💊", noun: "pharmacy" },
  repair: { icon: "🔧", noun: "repair shop" },
  shop: { icon: "🛒", noun: "shop" },
};

/** "fuel station" etc., falling back to the raw category. */
export const stopNoun = (category: string) => STOP_META[category]?.noun ?? category;

/** category -> index into that category's options; -1 = removed. Missing = 0 (best). */
export type StopChoice = Record<string, number>;

export type ChosenStop = {
  number: number;          // 1, 2, ... in driving order
  category: string;
  option: StopOption;
  index: number;           // which option is chosen
  total: number;           // how many options there are
};

/** The stops the user is keeping, in the order you reach them, numbered from 1. */
export function chosenStops(route: RouteOut, choice: StopChoice = {}): ChosenStop[] {
  const stops: Omit<ChosenStop, "number">[] = [];
  for (const plan of route.stops ?? []) {
    const index = choice[plan.category] ?? 0;
    if (index < 0 || plan.options.length === 0) continue;
    const i = Math.min(index, plan.options.length - 1);
    stops.push({ category: plan.category, option: plan.options[i], index: i, total: plan.options.length });
  }
  stops.sort((a, b) => a.option.along_m - b.option.along_m);
  return stops.map((s, i) => ({ ...s, number: i + 1 }));
}

export function stopName(option: StopOption): string {
  return option.name?.trim() || `Unnamed ${stopNoun(option.category)}`;
}

/** "22:51" from the backend's local ISO time. */
export function formatClock(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false });
}

/** "open till 23:00", "usually open till 23:00" (guessed hours) or "open 24/7". */
export function openText(option: StopOption): string {
  if (!option.open_until) return "open 24/7";
  const prefix = option.hours_source === "assumed" ? "usually open till" : "open till";
  const clock = formatClock(option.open_until);
  return `${prefix} ${clock === "00:00" || clock === "24:00" ? "midnight" : clock}`;
}
