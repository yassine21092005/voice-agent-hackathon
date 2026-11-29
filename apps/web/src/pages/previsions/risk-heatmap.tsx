/** Block 2 — products × delivery days, color = risk level (status colors + word in the tooltip and legend).
 *  Hatched cell = supply assumed (no supplier order yet). Click = choose the product for block 3. */
import { useMemo, useState } from "react";
import type { ShortageOutlook } from "./types";
import { cn } from "@/lib/cn";
import { fmtDate } from "@/lib/format";
import { Button } from "@/ui";
import {
  ChartTooltip, HatchDefs, LEVEL_FILL, LEVEL_LABEL, LegendItem, qty, shortDay, Swatch, TipRow, useWidth,
} from "./chart-utils";

const ROW = 26;
const HEAD = 24;
const LABEL_W = 210;
const MAX_CELL = 64;

export function RiskHeatmap({ outlook, selected, onPick }: { outlook: ShortageOutlook; selected?: string; onPick: (id: string) => void }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<{ r: number; c: number } | null>(null);
  const [showAll, setShowAll] = useState(false);
  const rows = useMemo(
    () => (showAll ? outlook.items : outlook.items.filter((i) => i.days.some((d) => d.level !== "low"))),
    [outlook, showAll],
  );
  const hidden = outlook.items.length - outlook.items.filter((i) => i.days.some((d) => d.level !== "low")).length;
  const n = outlook.days.length;
  const cell = n ? Math.min(MAX_CELL, Math.max(18, Math.floor((width - LABEL_W) / n))) : 0;
  const H = HEAD + rows.length * ROW + 4;
  const h = hover ? { item: rows[hover.r], day: rows[hover.r]?.days[hover.c] } : null;

  return (
    <div className="flex flex-col gap-2">
      <div className="w-full overflow-hidden rounded-[6px] border border-border bg-card px-3 py-2">
      <div ref={ref} className="relative w-full" onMouseLeave={() => setHover(null)}>
        {width > 0 && rows.length ? (
          <svg width={width} height={H} role="img" aria-label="Niveau de risque de rupture par produit et par jour de livraison" className="block">
            {(["high", "medium", "low"] as const).map((l) => <HatchDefs key={l} id={`hm-hatch-${l}`} color={LEVEL_FILL[l]} />)}
            {outlook.days.map((d, c) => (
              <text key={d} x={LABEL_W + c * cell + cell / 2} y={14} textAnchor="middle" className="fill-muted-foreground text-[10.5px]">
                {shortDay(d, fmtDate)}
              </text>
            ))}
            {rows.map((item, r) => {
              const y = HEAD + r * ROW;
              const isSel = item.productId === selected;
              return (
                <g key={item.productId} className="cursor-pointer" onClick={() => onPick(item.productId)}>
                  {isSel ? <rect x={0} y={y} width={LABEL_W + n * cell} height={ROW} fill="hsl(var(--row-selected))" rx={3} /> : null}
                  <text x={4} y={y + ROW / 2} dy="0.32em" className={cn("text-[12px]", isSel ? "fill-foreground font-medium" : "fill-secondary-foreground")}>
                    {item.productName.length > 30 ? `${item.productName.slice(0, 29)}…` : item.productName}
                  </text>
                  {item.days.map((d, c) => {
                    const on = hover?.r === r && hover?.c === c;
                    return (
                      <g key={d.date} onMouseEnter={() => setHover({ r, c })}>
                        <rect
                          x={LABEL_W + c * cell + 1} y={y + 3} width={cell - 2} height={ROW - 6} rx={3}
                          fill={d.supplyAssumed ? `url(#hm-hatch-${d.level})` : LEVEL_FILL[d.level]}
                          fillOpacity={d.supplyAssumed ? 1 : d.level === "low" ? 0.28 : 0.85}
                          stroke={on ? "hsl(var(--foreground))" : "hsl(var(--card))"} strokeWidth={on ? 1.5 : 2}
                        />
                      </g>
                    );
                  })}
                </g>
              );
            })}
          </svg>
        ) : (
          <div className="py-4 text-[13px] text-muted-foreground">Aucun produit à risque sur la période.</div>
        )}
        {h?.item && h.day && hover ? (
          <ChartTooltip container={ref} anchor={{ x: LABEL_W + hover.c * cell, y: HEAD + hover.r * ROW + 3, w: cell, h: ROW - 6 }}>
            <div className="font-medium">{h.item.productName}</div>
            <div className="mb-1 text-muted-foreground">{fmtDate(h.day.date)} · risque {LEVEL_LABEL[h.day.level].toLowerCase()}</div>
            <TipRow label="Disponible" value={`${qty(h.day.supply, h.item.unit)}${h.day.supplyAssumed ? " (supposé)" : ""}`} />
            <TipRow label="Demande prévue" value={`${qty(h.day.forecast, h.item.unit)} (jusqu'à ${qty(h.day.high)})`} />
            <div className="mt-1 whitespace-normal text-muted-foreground">{h.day.reason}</div>
          </ChartTooltip>
        ) : null}
      </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <LegendItem swatch={<Swatch color={LEVEL_FILL.high} />}>Élevé</LegendItem>
        <LegendItem swatch={<Swatch color={LEVEL_FILL.medium} />}>Moyen</LegendItem>
        <LegendItem swatch={<Swatch color={LEVEL_FILL.low} className="opacity-40" />}>Faible</LegendItem>
        <LegendItem swatch={<Swatch color={LEVEL_FILL.low} kind="hatch" />}>Hachuré : approvisionnement supposé (pas encore commandé)</LegendItem>
        {hidden > 0 ? (
          <Button size="sm" variant="ghost" className="ml-auto" onClick={() => setShowAll((v) => !v)}>
            {showAll ? "Replier les produits sans alerte" : `+ ${hidden} produits sans alerte`}
          </Button>
        ) : null}
      </div>
    </div>
  );
}
