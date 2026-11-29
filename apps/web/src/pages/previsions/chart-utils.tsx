/** Shared pieces of the forecast charts (hand-rolled SVG, chart tokens, no chart lib — see dashboard/revenue-chart.tsx). */
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import type { RiskLevel, Unit } from "./types";
import { cn } from "@/lib/cn";
import { fmtNumber, UNIT_LABEL } from "@/lib/format";
import type { Tone } from "@/ui";

export function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.floor(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

/** "Nice" ceiling for a y axis, with fine steps (1 · 1.2 · 1.5 · 2 · 2.5 · 3 · 4 · 5 · 6 · 8 · 10) so the data fills the plot. */
export function niceMax(v: number) {
  if (v <= 0) return 10;
  const p = 10 ** Math.floor(Math.log10(v));
  const n = v / p;
  return ([1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((s) => n <= s) ?? 10) * p;
}

// ── Risk levels: status colors, always with their word (never color alone) ──
export const LEVEL_LABEL: Record<RiskLevel, string> = { high: "Élevé", medium: "Moyen", low: "Faible" };
export const LEVEL_TONE: Record<RiskLevel, Tone> = { high: "destructive", medium: "warning", low: "success" };
export const LEVEL_FILL: Record<RiskLevel, string> = {
  high: "hsl(var(--destructive))",
  medium: "hsl(var(--warning))",
  low: "hsl(var(--success))",
};
export const LEVEL_RANK: Record<RiskLevel, number> = { high: 2, medium: 1, low: 0 };

/** "12 kg", "3,5 douz." — numbers ≥ 10 rounded, as read aloud by the agent. */
export const qty = (v: number | null | undefined, unit?: Unit | string) => {
  if (v == null) return "—";
  const n = v >= 10 ? Math.round(v) : Math.round(v * 10) / 10;
  return `${fmtNumber(n)}${unit ? ` ${UNIT_LABEL[unit as Unit] ?? unit}` : ""}`;
};
/** Same vocabulary everywhere: « disponible » (stock + confirmed arrivals) · « demandé » (forecast, band « jusqu'à »). */
export const coverageText = (supply: number, forecast: number, high: number, unit: Unit | string, assumed?: boolean) =>
  `${qty(supply, unit)} disponibles${assumed ? " (supposés)" : ""} · ${qty(forecast, unit)} demandés (jusqu'à ${qty(high)})`;

/** Diagonal hatch for "assumed" values (no supplier order yet). Put once per <svg>, reference with url(#id). */
export function HatchDefs({ id, color }: { id: string; color: string }) {
  return (
    <defs>
      <pattern id={id} width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect width="5" height="5" fill={color} fillOpacity={0.18} />
        <line x1="0" y1="0" x2="0" y2="5" stroke={color} strokeWidth="2" strokeOpacity={0.75} />
      </pattern>
    </defs>
  );
}

/** The hovered mark's box, in px relative to the chart's container (`container` of ChartTooltip). */
export interface Anchor { x: number; y: number; w?: number; h?: number }

/**
 * Chart tooltip, portalled to <body> (position fixed, z-[58]: above every frame, popover and side panel; below toasts),
 * so no `overflow: hidden` parent can clip it. Placement: above the mark, centered; below it if it would leave the
 * screen at the top; on the right / left of the mark if it would leave the screen on the left / right.
 */
export function ChartTooltip({ container, anchor, children }: { container: RefObject<HTMLElement | null>; anchor: Anchor; children: ReactNode }) {
  const tipRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  useLayoutEffect(() => {
    const box = container.current?.getBoundingClientRect();
    const tip = tipRef.current;
    if (!box || !tip) return;
    const M = 8; // screen margin
    const G = 8; // gap to the mark
    const ax = box.left + anchor.x;
    const ay = box.top + anchor.y;
    const aw = anchor.w ?? 0;
    const ah = anchor.h ?? 0;
    const tw = tip.offsetWidth;
    const th = tip.offsetHeight;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const midY = ay + ah / 2 - th / 2;
    let left = ax + aw / 2 - tw / 2;
    let top = ay - th - G;
    if (top < M) top = ay + ah + G; // no room above: below the mark
    if (left < M) [left, top] = [ax + aw + G, midY]; // would leave on the left: on the mark's right
    else if (left + tw > vw - M) [left, top] = [ax - tw - G, midY]; // would leave on the right: on its left
    left = Math.min(Math.max(left, M), Math.max(M, vw - tw - M));
    top = Math.min(Math.max(top, M), Math.max(M, vh - th - M));
    if (!pos || Math.abs(pos.left - left) > 0.5 || Math.abs(pos.top - top) > 0.5) setPos({ left, top });
  });
  return createPortal(
    <div
      ref={tipRef}
      role="tooltip"
      className="pointer-events-none fixed z-[58] rounded-[4px] border border-border bg-card px-2 py-1.5 text-[12px] leading-[1.45] text-foreground shadow-pop"
      style={{ left: pos?.left ?? -9999, top: pos?.top ?? -9999, maxWidth: 320, visibility: pos ? "visible" : "hidden" }}
    >
      {children}
    </div>,
    document.body,
  );
}

export function TipRow({ label, value, swatch }: { label: ReactNode; value: ReactNode; swatch?: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 whitespace-nowrap">
      <span className="flex items-center gap-1.5 text-muted-foreground">{swatch}{label}</span>
      <span className="num font-medium text-foreground">{value}</span>
    </div>
  );
}

/** Legend item: a small mark + its text (text stays in text ink, never in the series color). */
export function LegendItem({ swatch, children }: { swatch: ReactNode; children: ReactNode }) {
  return <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-[11.5px] text-muted-foreground">{swatch}{children}</span>;
}
export function Swatch({ color, kind = "box", dashed, className }: { color: string; kind?: "box" | "line" | "band" | "hatch" | "tri"; dashed?: boolean; className?: string }) {
  if (kind === "line")
    return <svg width="16" height="8" className={className} aria-hidden><line x1="1" x2="15" y1="4" y2="4" stroke={color} strokeWidth="2" strokeDasharray={dashed ? "3 2" : undefined} strokeLinecap="round" /></svg>;
  if (kind === "band") return <span className={cn("inline-block h-2.5 w-3.5 rounded-[2px]", className)} style={{ background: color, opacity: 0.22 }} aria-hidden />;
  if (kind === "hatch")
    return (
      <svg width="12" height="10" className={className} aria-hidden>
        <HatchDefs id={`sw-${color.replace(/\W/g, "")}`} color={color} />
        <rect width="12" height="10" rx="2" fill={`url(#sw-${color.replace(/\W/g, "")})`} />
      </svg>
    );
  if (kind === "tri") return <svg width="10" height="9" className={className} aria-hidden><path d="M5 0 L10 9 L0 9 Z" fill={color} /></svg>;
  return <span className={cn("inline-block h-2.5 w-2.5 rounded-[2px]", className)} style={{ background: color }} aria-hidden />;
}

/** Short day label: "mer. 25" */
export const shortDay = (iso: string, fmt: (d: string) => string) => fmt(iso).replace(/\s\S+\.?$/, "");
