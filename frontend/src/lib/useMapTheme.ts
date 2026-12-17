"use client";

import { useCallback, useLayoutEffect, useSyncExternalStore } from "react";
import {
  THEME_COLOR, THEME_STORAGE_KEY, themeForTime, type ResolvedTheme, type ThemeMode,
} from "./theme";

/**
 * Day/Night controller for the whole app.
 *
 *   const { mode, theme, setMode } = useMapTheme();
 *
 * - mode:  what the user picked - "auto" (default), "day" or "night". Saved in localStorage.
 * - theme: what is shown right now. In auto it follows local time (day 06:00-18:30) and
 *          re-checks every 30 s, so the app flips to night at 18:30 on its own.
 * - Writes data-theme on <html>, which switches every CSS token. RouteMap receives `theme`
 *   and swaps its tile style in place, keeping the route and camera.
 */

const MODE_EVENT = "routewise:theme-mode";
let memoryMode: ThemeMode = "auto"; // used when localStorage is blocked (private mode etc.)

function readMode(): ThemeMode {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    return saved === "day" || saved === "night" ? saved : "auto";
  } catch {
    return memoryMode;
  }
}

function subscribeMode(onChange: () => void) {
  window.addEventListener("storage", onChange);   // other tabs
  window.addEventListener(MODE_EVENT, onChange);  // this tab
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(MODE_EVENT, onChange);
  };
}

function subscribeClock(onChange: () => void) {
  const id = window.setInterval(onChange, 30_000);
  return () => window.clearInterval(id);
}

const readClockTheme = (): ResolvedTheme => themeForTime(new Date());

export function useMapTheme() {
  // useSyncExternalStore reads browser-only values without hydration errors:
  // the server render uses the fallbacks, the browser then switches to the real values.
  const mode = useSyncExternalStore(subscribeMode, readMode, (): ThemeMode => "auto");
  const clockTheme = useSyncExternalStore(subscribeClock, readClockTheme,
    (): ResolvedTheme => "night");
  const theme: ResolvedTheme = mode === "auto" ? clockTheme : mode;

  // Before paint: keep <html data-theme> in sync (also re-applies it after React's
  // development remount clears the attribute the boot script set).
  useLayoutEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    // phone status bar / installed-app title bar follows the theme too
    document.querySelectorAll('meta[name="theme-color"]').forEach((meta) => {
      meta.setAttribute("content", THEME_COLOR[theme]);
    });
  }, [theme]);

  const setMode = useCallback((next: ThemeMode) => {
    memoryMode = next;
    try {
      if (next === "auto") localStorage.removeItem(THEME_STORAGE_KEY);
      else localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      /* storage blocked: memoryMode keeps the choice for this visit */
    }
    window.dispatchEvent(new Event(MODE_EVENT));
  }, []);

  return { mode, theme, setMode };
}
