/** Block 3 — one product, ONE chart, one scale (its unit):
 *   · demand: real over the last 90 delivery days (solid), forecast afterwards (dashed) with a discreet 10–90 % band;
 *   · « disponible »: stock on the morning of each past day (rebuilt from lots + movements), then the projection
 *     (solid, then dashed — same line style as the demand, other color);
 *   · the area between them: green where the stock is above the demand, red where it is below, cut exactly where the
 *     two curves cross;
 *   · past shortage days: a light-red vertical band behind everything.
 *  Arrivals are in the tooltip (and the stats next to the chart). Hover = crosshair + tooltip of the day. */
import { useMemo, useState } from "react";
import type { ProductForecast } from "./types";
import { fmtDate } from "@/lib/format";
import { ChartTooltip, LegendItem, LEVEL_LABEL, niceMax, qty, Swatch, TipRow, useWidth } from "./chart-utils";

const H = 290;
const PAD = { left: 44, right: 10, top: 10, bottom: 22 };
const C_DEMAND = "hsl(var(--chart-4))";
const C_SUPPLY = "hsl(var(--foreground))";
const C_ABOVE = "hsl(var(--success))";
const C_BELOW = "hsl(var(--destructive))";
const C_SHORT = "hsl(var(--destructive))";

interface Pt {
  date: string;
  future: boolean;
  demand: number; // real demand (past) or forecast (future)
  supply: number; // available that morning (past) or projected (future)
  low?: number;
  high?: number;
  ordered?: number;
  arrivals: number;
  assumed?: boolean;
  shortage?: boolean;
  level?: "low" | "medium" | "high";
}

/** Fill between the supply (S) and demand (D) polylines: one path for S ≥ D, one for S < D, split at crossings.
 *  `s` and `d` are SVG y coordinates: the y axis points DOWN, so "supply above demand" means s < d. */
function gapPaths(xs: number[], s: number[], d: number[]) {
  let above = "";
  let below = "";
  const poly = (pts: [number, number][]) => `M${pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" L")} Z`;
  for (let i = 0; i + 1 < xs.length; i++) {
    const d0 = d[i] - s[i]; // > 0: supply above demand (smaller y)
    const d1 = d[i + 1] - s[i + 1];
    const [x0, x1] = [xs[i], xs[i + 1]];
    if (d0 >= 0 && d1 >= 0) above += poly([[x0, s[i]], [x1, s[i + 1]], [x1, d[i + 1]], [x0, d[i]]]);
    else if (d0 <= 0 && d1 <= 0) below += poly([[x0, s[i]], [x1, s[i + 1]], [x1, d[i + 1]], [x0, d[i]]]);
    else {
      const t = d0 / (d0 - d1); // crossing point
      const xi = x0 + t * (x1 - x0);
      const yi = s[i] + t * (s[i + 1] - s[i]);
      const first = poly([[x0, s[i]], [xi, yi], [x0, d[i]]]);
      const second = poly([[xi, yi], [x1, s[i + 1]], [x1, d[i + 1]]]);
      if (d0 > 0) { above += first; below += second; } else { below += first; above += second; }
    }
  }
  return { above, below };
}

export function DemandChart({ data }: { data: ProductForecast }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const unit = data.product.unit;
  const pts: Pt[] = useMemo(() => [
    ...data.history.map((d) => ({ date: d.date, future: false, demand: d.demand, supply: d.available, arrivals: d.arrivals, shortage: d.shortage })),
    ...data.days.map((d) => ({
      date: d.date, future: true, demand: d.forecast, supply: d.supply, low: d.low, high: d.high, ordered: d.ordered,
      arrivals: d.arrivals, assumed: d.supplyAssumed, level: d.level,
    })),
  ], [data]);

  const max = niceMax(Math.max(1, ...pts.map((p) => Math.max(p.demand, p.supply, p.high ?? 0))));
  const innerW = Math.max(0, width - PAD.left - PAD.right);
  const innerH = H - PAD.top - PAD.bottom;
  const step = pts.length ? innerW / pts.length : 0;
  const cx = (i: number) => PAD.left + i * step + step / 2;
  const y = (v: number) => PAD.top + innerH * (1 - v / max);
  const todayIdx = data.history.length - 1;
  const last = pts.length - 1;
  const futureFrom = todayIdx + 1;

  const xs = pts.map((_, i) => cx(i));
  const sy = pts.map((p) => y(p.supply));
  const dy = pts.map((p) => y(p.demand));
  const gaps = gapPaths(xs, sy, dy); // ~100 points: cheap, recomputed on hover is fine
  const path = (ys: number[], from: number, to: number) =>
    ys.slice(from, to + 1).map((v, k) => `${k ? "L" : "M"}${xs[from + k].toFixed(1)},${v.toFixed(1)}`).join(" ");
  const band = futureFrom <= last
    ? `M${pts.slice(futureFrom).map((p, k) => `${xs[futureFrom + k].toFixed(1)},${y(p.high ?? p.demand).toFixed(1)}`).join(" L")} ` +
      `L${pts.slice(futureFrom).map((p, k) => [xs[futureFrom + k], y(p.low ?? p.demand)] as const).reverse().map(([x, v]) => `${x.toFixed(1)},${v.toFixed(1)}`).join(" L")} Z`
    : "";
  const labelEvery = Math.max(1, Math.round(pts.length / 8));
  const h = hover != null ? pts[hover] : null;

  return (
    <div className="flex flex-col gap-2">
      <div ref={ref} className="relative w-full" style={{ height: H }} onMouseLeave={() => setHover(null)}>
        {width > 0 ? (
          <svg width={width} height={H} role="img" aria-label={`Demande et disponible : ${data.product.name}`} className="block">
            {/* past shortage days: light-red bands behind everything */}
            {pts.map((p, i) => p.shortage ? (
              <rect key={`s${i}`} x={cx(i) - step / 2} y={PAD.top} width={Math.max(step, 2)} height={innerH} fill={C_SHORT} fillOpacity={0.16} />
            ) : null)}
            {/* future area + grid */}
            {futureFrom <= last ? <rect x={cx(futureFrom) - step / 2} y={PAD.top} width={(last - futureFrom + 1) * step} height={innerH} fill="hsl(var(--muted))" fillOpacity={0.55} /> : null}
            {[0, max / 2, max].map((t) => (
              <g key={t}>
                <line x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} stroke="hsl(var(--border))" strokeDasharray={t ? "2 3" : undefined} />
                <text x={PAD.left - 6} y={y(t)} dy="0.32em" textAnchor="end" className="num fill-muted-foreground text-[10.5px]">{qty(t)}</text>
              </g>
            ))}
            {/* discreet 10–90 % band (future), then the green / red gap */}
            <path d={band} fill={C_DEMAND} fillOpacity={0.07} stroke={C_DEMAND} strokeOpacity={0.18} strokeDasharray="2 3" />
            {/* semi-transparent so the curves stay readable; stronger in dark mode (dark surface) */}
            <path d={gaps.above} fill={C_ABOVE} className="[fill-opacity:0.2] dark:[fill-opacity:0.42]" />
            <path d={gaps.below} fill={C_BELOW} className="[fill-opacity:0.26] dark:[fill-opacity:0.45]" />
            {/* today */}
            <line x1={cx(todayIdx) + step / 2} x2={cx(todayIdx) + step / 2} y1={PAD.top} y2={PAD.top + innerH} stroke="hsl(var(--muted-foreground))" strokeDasharray="3 3" strokeOpacity={0.7} />
            <text x={cx(todayIdx) + step / 2 + 4} y={PAD.top + 10} className="fill-muted-foreground text-[10.5px]">auj.</text>
            {/* curves: past solid, future dashed (joined at today) */}
            <path d={path(dy, 0, todayIdx)} fill="none" stroke={C_DEMAND} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
            <path d={path(sy, 0, todayIdx)} fill="none" stroke={C_SUPPLY} strokeOpacity={0.85} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
            {futureFrom <= last ? (
              <>
                <path d={path(dy, todayIdx, last)} fill="none" stroke={C_DEMAND} strokeWidth={2} strokeDasharray="5 3" strokeLinejoin="round" />
                <path d={path(sy, todayIdx, last)} fill="none" stroke={C_SUPPLY} strokeOpacity={0.85} strokeWidth={2} strokeDasharray="5 3" strokeLinejoin="round" />
              </>
            ) : null}
            {/* x labels */}
            {pts.map((p, i) => (i % labelEvery === last % labelEvery || i === futureFrom) && i !== todayIdx ? (
              <text key={`l${i}`} x={cx(i)} y={H - 6} textAnchor="middle" className="fill-muted-foreground text-[10.5px]">{fmtDate(p.date).replace(/^\S+\s/, "")}</text>
            ) : null)}
            {/* crosshair + markers + hit areas */}
            {hover != null && h ? (
              <g pointerEvents="none">
                <line x1={cx(hover)} x2={cx(hover)} y1={PAD.top} y2={PAD.top + innerH} stroke="hsl(var(--foreground))" strokeOpacity={0.25} />
                <circle cx={cx(hover)} cy={y(h.demand)} r={4} fill={C_DEMAND} stroke="hsl(var(--card))" strokeWidth={2} />
                <circle cx={cx(hover)} cy={y(h.supply)} r={4} fill={C_SUPPLY} stroke="hsl(var(--card))" strokeWidth={2} />
              </g>
            ) : null}
            {pts.map((_, i) => (
              <rect key={`h${i}`} x={PAD.left + i * step} y={0} width={step} height={PAD.top + innerH} fill="transparent" onMouseEnter={() => setHover(i)} />
            ))}
          </svg>
        ) : null}
        {h && hover != null ? (
          <ChartTooltip container={ref} anchor={{ x: cx(hover) - step / 2, y: y(Math.max(h.demand, h.supply, h.high ?? 0)), w: step }}>
            <div className="mb-1 text-muted-foreground">
              {fmtDate(h.date)}{h.future ? ` · prévision${h.level ? ` · risque ${LEVEL_LABEL[h.level].toLowerCase()}` : ""}` : ""}
            </div>
            {h.future ? (
              <>
                <TipRow swatch={<Swatch color={C_DEMAND} kind="line" dashed />} label="Demande prévue" value={`${qty(h.demand, unit)} (jusqu'à ${qty(h.high)})`} />
                {h.ordered ? <TipRow label="Déjà commandé" value={qty(h.ordered, unit)} /> : null}
                <TipRow swatch={<Swatch color={C_SUPPLY} kind="line" dashed />} label={h.assumed ? "Disponible (supposé)" : "Disponible"} value={qty(h.supply, unit)} />
                <TipRow label={h.assumed ? "Arrivage supposé" : "Arrivage"} value={qty(h.arrivals, unit)} />
              </>
            ) : (
              <>
                <TipRow swatch={<Swatch color={C_DEMAND} kind="line" />} label="Demande" value={qty(h.demand, unit)} />
                <TipRow swatch={<Swatch color={C_SUPPLY} kind="line" />} label="Disponible au matin" value={qty(h.supply, unit)} />
                <TipRow label="Arrivage" value={qty(h.arrivals, unit)} />
                {h.shortage ? <div className="mt-1 flex items-center gap-1.5 text-foreground"><Swatch color={C_SHORT} className="opacity-40" />Rupture ce jour-là</div> : null}
              </>
            )}
          </ChartTooltip>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 pl-11">
        <LegendItem swatch={<Swatch color={C_DEMAND} kind="line" />}>Demande réelle</LegendItem>
        <LegendItem swatch={<Swatch color={C_DEMAND} kind="line" dashed />}>Demande prévue</LegendItem>
        <LegendItem swatch={<Swatch color={C_DEMAND} kind="band" className="opacity-50" />}>Fourchette 10–90 %</LegendItem>
        <LegendItem swatch={<Swatch color={C_SUPPLY} kind="line" />}>Disponible (tirets : projection)</LegendItem>
        <LegendItem swatch={<Swatch color={C_ABOVE} className="opacity-40" />}>Stock au-dessus de la demande</LegendItem>
        <LegendItem swatch={<Swatch color={C_BELOW} className="opacity-50" />}>Stock sous la demande</LegendItem>
        <LegendItem swatch={<Swatch color={C_SHORT} className="opacity-25" />}>Jour de rupture</LegendItem>
      </div>
    </div>
  );
}
