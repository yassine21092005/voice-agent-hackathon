/** Block 4 — seasonality of one product: mean demand per delivery day by month (12 bars) and by weekday (6 bars). */
import { useState } from "react";
import type { ProductForecast } from "./types";
import { parseDate } from "@/lib/format";
import { ChartTooltip, niceMax, qty, useWidth } from "./chart-utils";

const MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const MONTHS_LONG = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const WEEKDAYS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam."];
const WEEKDAYS_LONG = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"];

export function Seasonality({ data }: { data: ProductForecast }) {
  const { byMonth, byWeekday } = data.seasonality;
  const unit = data.product.unit;
  const today = parseDate(data.today);
  const month = today.getMonth();
  const weekday = (today.getDay() + 6) % 7;
  const hiM = byMonth.indexOf(Math.max(...byMonth));
  const loM = byMonth.indexOf(Math.min(...byMonth));
  const hiW = byWeekday.indexOf(Math.max(...byWeekday));
  const loW = byWeekday.indexOf(Math.min(...byWeekday));
  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <div className="min-w-0">
        <div className="mb-1 text-[12px] text-muted-foreground">Par mois · demande moyenne par jour de livraison</div>
        <Bars values={byMonth} labels={MONTHS} longLabels={MONTHS_LONG} highlight={month} unit={unit} highlightNote="mois en cours" />
        <p className="mt-1 text-[12px] text-muted-foreground">
          Pic en {MONTHS_LONG[hiM]} ({qty(byMonth[hiM], unit)}/jour), creux en {MONTHS_LONG[loM]} ({qty(byMonth[loM], unit)}).
        </p>
      </div>
      <div className="min-w-0">
        <div className="mb-1 text-[12px] text-muted-foreground">Par jour de la semaine</div>
        <Bars values={byWeekday} labels={WEEKDAYS} longLabels={WEEKDAYS_LONG} highlight={weekday < 6 ? weekday : -1} unit={unit} highlightNote="aujourd'hui" />
        <p className="mt-1 text-[12px] text-muted-foreground">
          Le {WEEKDAYS_LONG[hiW]} demande {byWeekday[loW] > 0 ? `${(byWeekday[hiW] / byWeekday[loW]).toFixed(1).replace(".", ",")} fois plus` : "plus"} que le {WEEKDAYS_LONG[loW]}.
        </p>
      </div>
    </div>
  );
}

const H = 120;
const PAD = { top: 8, bottom: 18, left: 34, right: 2 };

function Bars({ values, labels, longLabels, highlight, unit, highlightNote }: {
  values: number[]; labels: string[]; longLabels: string[]; highlight: number; unit: string; highlightNote: string;
}) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const max = niceMax(Math.max(1, ...values));
  const innerW = Math.max(0, width - PAD.left - PAD.right);
  const innerH = H - PAD.top - PAD.bottom;
  const step = values.length ? innerW / values.length : 0;
  const barW = Math.max(4, Math.min(28, step * 0.62));
  const y = (v: number) => PAD.top + innerH * (1 - v / max);
  return (
    <div ref={ref} className="relative w-full" style={{ height: H }} onMouseLeave={() => setHover(null)}>
      {width > 0 ? (
        <svg width={width} height={H} role="img" aria-label="Saisonnalité de la demande" className="block">
          {[0, max].map((t) => (
            <g key={t}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} stroke="hsl(var(--border))" strokeDasharray={t ? "2 3" : undefined} />
              <text x={PAD.left - 5} y={y(t)} dy="0.32em" textAnchor="end" className="num fill-muted-foreground text-[10.5px]">{qty(t)}</text>
            </g>
          ))}
          {values.map((v, i) => {
            const x = PAD.left + i * step + (step - barW) / 2;
            const hl = i === highlight;
            return (
              <g key={i} onMouseEnter={() => setHover(i)}>
                <rect x={x} y={y(v)} width={barW} height={Math.max(0, PAD.top + innerH - y(v))} rx={2}
                  fill={hl ? "hsl(var(--primary))" : "hsl(var(--chart-1))"}
                  fillOpacity={hover == null ? (hl ? 1 : 0.6) : hover === i ? 1 : 0.35} />
                <rect x={PAD.left + i * step} y={PAD.top} width={step} height={innerH} fill="transparent" />
                <text x={PAD.left + i * step + step / 2} y={H - 4} textAnchor="middle" className={hl ? "fill-foreground text-[10.5px] font-medium" : "fill-muted-foreground text-[10.5px]"}>{labels[i]}</text>
              </g>
            );
          })}
        </svg>
      ) : null}
      {hover != null ? (
        <ChartTooltip container={ref} anchor={{ x: PAD.left + hover * step + (step - barW) / 2, y: y(values[hover]), w: barW }}>
          <div className="text-muted-foreground">{longLabels[hover]}{hover === highlight ? ` · ${highlightNote}` : ""}</div>
          <div className="num font-medium">{qty(values[hover], unit)} demandés en moyenne</div>
        </ChartTooltip>
      ) : null}
    </div>
  );
}
