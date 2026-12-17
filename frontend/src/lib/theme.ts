/**
 * RouteWise "Tactical HUD" theme: shared constants for the CSS tokens (globals.css),
 * the useMapTheme hook, the no-flash boot script and the map's paint colours.
 *
 * Map colours live here (not in CSS) because MapLibre paints with plain colour strings.
 * Keep them in step with the CSS variables in src/app/globals.css.
 */

export type ThemeMode = "auto" | "day" | "night";
export type ResolvedTheme = "day" | "night";

export const THEME_STORAGE_KEY = "routewise.theme";
export const DAY_START_MIN = 6 * 60;          // 06:00 -> day
export const NIGHT_START_MIN = 18 * 60 + 30;  // 18:30 -> night

/** Day from 06:00 to 18:30 local time, night otherwise. */
export function themeForTime(date: Date): ResolvedTheme {
  const minutes = date.getHours() * 60 + date.getMinutes();
  return minutes >= DAY_START_MIN && minutes < NIGHT_START_MIN ? "day" : "night";
}

/**
 * Runs in <head> before the first paint, so the page never flashes the wrong theme.
 * A saved manual choice wins; otherwise local time decides. Without JavaScript,
 * prefers-color-scheme picks the theme (see globals.css).
 */
export const THEME_BOOT_SCRIPT = `(function(){var t=null;try{var m=localStorage.getItem("${THEME_STORAGE_KEY}");if(m==="day"||m==="night")t=m;}catch(e){}if(!t){var d=new Date(),x=d.getHours()*60+d.getMinutes();t=x>=${DAY_START_MIN}&&x<${NIGHT_START_MIN}?"day":"night";}document.documentElement.setAttribute("data-theme",t);})()`;

/** Browser / phone status-bar colour per theme (matches --surface / --bg). */
export const THEME_COLOR: Record<ResolvedTheme, string> = {
  night: "#0F1115",
  day: "#F4F6F9",
};

/** Muted base maps (free OpenFreeMap tiles, no key): low-contrast roads so the HUD pops. */
export const MAP_STYLE: Record<ResolvedTheme, string> = {
  night: "https://tiles.openfreemap.org/styles/dark",
  day: "https://tiles.openfreemap.org/styles/positron",
};

export type PinColor = "red" | "blue" | "yellow" | "green";

export type MapPalette = {
  routeSafest: string;   // the active "safest" route: the one electric accent
  routeFastest: string;
  routeOther: string;
  casing: string;        // outline under route lines and pins
  glowOpacity: number;   // HUD glow under the selected route
  pins: Record<PinColor, string>;
  startMarker: string;
  endMarker: string;
};

export const MAP_PALETTE: Record<ResolvedTheme, MapPalette> = {
  night: {
    routeSafest: "#00F0FF",
    routeFastest: "#C7CFDB",
    routeOther: "#4B5361",
    casing: "#0A0B0E",
    glowOpacity: 0.45,
    // calm emerald, not neon lime: electric colours stay reserved for the route + alerts
    pins: { red: "#FF4D5E", blue: "#3D8BFF", yellow: "#FFB800", green: "#34D399" },
    startMarker: "#E7ECF3",
    endMarker: "#FF4D5E",
  },
  day: {
    routeSafest: "#007A87",
    routeFastest: "#3B4452",
    routeOther: "#A3ABB8",
    casing: "#FFFFFF",
    glowOpacity: 0.18,
    pins: { red: "#C81E2E", blue: "#1D4ED8", yellow: "#D97706", green: "#15803D" },
    startMarker: "#0F1115",
    endMarker: "#C81E2E",
  },
};
