"use client";

import { useRef, useState, type CSSProperties, type PointerEvent } from "react";

/**
 * Mobile bottom sheet with three snap points. Desktop ignores it (the panel is a sidebar
 * at md+ widths), so none of this needs to know the screen size.
 *
 *   peek - just the header + the result summary, map almost full-screen
 *   half - about half the screen
 *   full - nearly full screen, for typing and reading the cards
 *
 * Drag the handle/header to resize; let go and it snaps to the nearest point.
 * A tap (no drag) steps peek -> half -> full -> peek.
 */
export type Snap = "peek" | "half" | "full";

const SNAP_CSS: Record<Snap, string> = { peek: "148px", half: "52dvh", full: "92dvh" };
const ORDER: Snap[] = ["peek", "half", "full"];
const TAP_PX = 6;

function snapPx(snap: Snap, vh: number): number {
  return snap === "peek" ? 148 : snap === "half" ? 0.52 * vh : 0.92 * vh;
}

export function useBottomSheet(initial: Snap = "half") {
  const [snap, setSnap] = useState<Snap>(initial);
  const [dragPx, setDragPx] = useState<number | null>(null);
  const drag = useRef<{ startY: number; startH: number; moved: boolean } | null>(null);
  const sheetRef = useRef<HTMLElement | null>(null);

  const handleProps = {
    onPointerDown(e: PointerEvent<HTMLElement>) {
      if (!sheetRef.current) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      drag.current = {
        startY: e.clientY,
        startH: sheetRef.current.getBoundingClientRect().height,
        moved: false,
      };
    },
    onPointerMove(e: PointerEvent<HTMLElement>) {
      const d = drag.current;
      if (!d) return;
      const dy = d.startY - e.clientY;
      if (Math.abs(dy) > TAP_PX) d.moved = true;
      if (!d.moved) return;
      const max = window.innerHeight * 0.95;
      setDragPx(Math.min(max, Math.max(110, d.startH + dy)));
    },
    onPointerUp(e: PointerEvent<HTMLElement>) {
      const d = drag.current;
      drag.current = null;
      if (!d) return;
      if (!d.moved) {
        setSnap((s) => ORDER[(ORDER.indexOf(s) + 1) % ORDER.length]);
        return;
      }
      const h = d.startH + (d.startY - e.clientY);
      const vh = window.innerHeight;
      const nearest = ORDER.reduce((best, s) =>
        Math.abs(snapPx(s, vh) - h) < Math.abs(snapPx(best, vh) - h) ? s : best);
      setSnap(nearest);
      setDragPx(null);
    },
    onPointerCancel() {
      drag.current = null;
      setDragPx(null);
    },
  };

  const style = {
    "--sheet-h": dragPx !== null ? `${dragPx}px` : SNAP_CSS[snap],
  } as CSSProperties;

  return { snap, setSnap, dragging: dragPx !== null, sheetRef, handleProps, style };
}
