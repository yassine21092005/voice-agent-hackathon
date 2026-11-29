/** « Méthode » tab — block 5 (why shortages happen: arrivals on shortage days vs other days, rock fish),
 *  block 6 (model reliability: backtest table + grouped bars, best method highlighted) and block 7 (the risk levels
 *  replayed the day before vs real shortages: precision, recall, false alerts). Data: GET /api/forecast/backtest. */
import { useState } from "react";
import type { BacktestAlerts, ForecastBacktest } from "./types";
import { fmtDate, fmtNumber } from "@/lib/format";
import { Stat, StatGrid, Table, TableFrame, TBody, TD, TH, THead, TR } from "@/ui";
import { ChartTooltip, LegendItem, niceMax, qty, Swatch, TipRow, useWidth } from "./chart-utils";

const C_SHORT = "hsl(var(--chart-5))";
const C_NORMAL = "hsl(var(--chart-1))";
const C_H = "hsl(var(--chart-4))";
const H_OPACITY = [1, 0.62, 0.32]; // one hue, light → dark by horizon (ordinal)
/** Two-line x-axis labels of the backtest methods (full labels in the table and the tooltip). */
const AXIS_LABEL: Record<string, [string, string]> = {
  week: ["Moyenne", "de la semaine"],
  dow: ["Même jour", "de semaine"],
  har: ["HAR", "(jour, sem., mois)"],
  har_dow: ["HAR", "+ jour de sem."],
  har_dow_season: ["HAR + jour", "+ saison"],
};

const shortName = (name: string) => name.replace(/ \(.*\)$/, "").replace(/ de (roche|Méditerranée)$/, "").replace(/ rouge$/, "");
const pct = (v: number) => `${fmtNumber(v)} %`;

// ───────── Block 5 ─────────

export function ShortageCauses({ data }: { data: ForecastBacktest }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const rows = data.shortages.filter((s) => s.arrivalsNormal != null && s.arrivalsShortage != null);
  const H = 220;
  const PAD = { top: 18, bottom: 34, left: 40, right: 4 };
  const max = niceMax(Math.max(1, ...rows.map((r) => Math.max(r.arrivalsNormal ?? 0, r.arrivalsShortage ?? 0))));
  const innerW = Math.max(0, width - PAD.left - PAD.right);
  const innerH = H - PAD.top - PAD.bottom;
  const step = rows.length ? innerW / rows.length : 0;
  const barW = Math.max(4, Math.min(22, step * 0.32));
  const y = (v: number) => PAD.top + innerH * (1 - v / max);
  const drops = rows.map((r) => 1 - (r.arrivalsShortage ?? 0) / (r.arrivalsNormal || 1));
  const median = (xs: number[]) => {
    const s = [...xs].sort((a, b) => a - b);
    return s.length ? (s.length % 2 ? s[(s.length - 1) / 2] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2) : 0;
  };
  // Median, not mean: a product with few shortage days (vive: 12) would pull a mean up.
  const ratioShort = median(rows.map((r) => r.demandRatioShortage ?? 0).filter(Boolean));
  const ratioNormal = median(rows.map((r) => r.demandRatioNormal ?? 0).filter(Boolean));
  const h = hover != null ? rows[hover] : null;

  return (
    <div className="flex flex-col gap-2">
      <div className="w-full rounded-[6px] border border-border bg-card px-3 pt-2">
      <div ref={ref} className="relative w-full" style={{ height: H }} onMouseLeave={() => setHover(null)}>
        {width > 0 ? (
          <svg width={width} height={H} role="img" aria-label="Arrivages les jours de rupture contre les autres jours" className="block">
            {[0, max / 2, max].map((t) => (
              <g key={t}>
                <line x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} stroke="hsl(var(--border))" strokeDasharray={t ? "2 3" : undefined} />
                <text x={PAD.left - 5} y={y(t)} dy="0.32em" textAnchor="end" className="num fill-muted-foreground text-[10.5px]">{qty(t)}</text>
              </g>
            ))}
            {rows.map((r, i) => {
              const gx = PAD.left + i * step + step / 2;
              const dim = hover != null && hover !== i ? 0.4 : 1;
              const bars = [
                { v: r.arrivalsShortage ?? 0, c: C_SHORT, x: gx - barW - 1 },
                { v: r.arrivalsNormal ?? 0, c: C_NORMAL, x: gx + 1 },
              ];
              return (
                <g key={r.productId} onMouseEnter={() => setHover(i)}>
                  {bars.map((b, k) => (
                    <g key={k}>
                      <rect x={b.x} y={y(b.v)} width={barW} height={Math.max(0, PAD.top + innerH - y(b.v))} rx={2} fill={b.c} fillOpacity={0.85 * dim} />
                      <text x={b.x + barW / 2} y={y(b.v) - 4} textAnchor="middle" className="num fill-secondary-foreground text-[10px]">{Math.round(b.v)}</text>
                    </g>
                  ))}
                  <rect x={PAD.left + i * step} y={PAD.top} width={step} height={innerH} fill="transparent" />
                  <text x={gx} y={H - 18} textAnchor="middle" className="fill-secondary-foreground text-[11px]">{shortName(r.productName)}</text>
                  <text x={gx} y={H - 5} textAnchor="middle" className="num fill-muted-foreground text-[10px]">−{Math.round(drops[i] * 100)} %</text>
                </g>
              );
            })}
          </svg>
        ) : null}
        {h && hover != null ? (
          <ChartTooltip container={ref} anchor={{ x: PAD.left + hover * step + step / 2 - barW - 1, y: y(Math.max(h.arrivalsNormal ?? 0, h.arrivalsShortage ?? 0)), w: 2 * barW + 2 }}>
            <div className="mb-1 font-medium">{h.productName}</div>
            <TipRow swatch={<Swatch color={C_SHORT} />} label="Arrivages, jours de rupture" value={qty(h.arrivalsShortage, "kg")} />
            <TipRow swatch={<Swatch color={C_NORMAL} />} label="Arrivages, autres jours" value={qty(h.arrivalsNormal, "kg")} />
            <TipRow label="Demande / prévision, jours de rupture" value={fmtNumber(h.demandRatioShortage)} />
            <TipRow label="Demande / prévision, autres jours" value={fmtNumber(h.demandRatioNormal)} />
            <TipRow label="Jours de rupture (3 ans)" value={h.shortageDays} />
            <TipRow label="Lignes en rupture" value={pct(h.shortageLinesPct)} />
          </ChartTooltip>
        ) : null}
      </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <LegendItem swatch={<Swatch color={C_SHORT} />}>Arrivages (veille + jour), jours de rupture</LegendItem>
        <LegendItem swatch={<Swatch color={C_NORMAL} />}>Arrivages (veille + jour), autres jours</LegendItem>
        <span className="text-[11.5px] text-muted-foreground">Sous chaque nom : la baisse des arrivages les jours de rupture.</span>
      </div>
      <p className="text-[13px] leading-[1.5] text-secondary-foreground">
        Poissons de roche, sur 3 ans : les jours de rupture, la demande est normale (demande / prévision : {fmtNumber(Math.round(ratioShort * 100) / 100)} en médiane,
        contre {fmtNumber(Math.round(ratioNormal * 100) / 100)} les autres jours) et les arrivages sont de {Math.round(Math.min(...drops) * 100)} à {Math.round(Math.max(...drops) * 100)} % plus bas.
        C'est une coïncidence mesurée, pas une cause démontrée : rejouées la veille (plus bas), les alertes ne permettent pas d'annoncer ces ruptures.
      </p>
    </div>
  );
}

// ───────── Block 7: alerts replayed the day before ─────────

export function AlertsReplay({ alerts: a }: { alerts: BacktestAlerts }) {
  const lv = Object.fromEntries(a.levels.map((l) => [l.level, l])) as Record<string, BacktestAlerts["levels"][number]>;
  const high = lv.high ?? { days: 0, hits: 0 };
  const cause = Object.fromEntries(a.causes.map((c) => [c.cause, c]));
  // From the raw counts, not the rounded percentages (0,6 / 0,4 would say 1,5 for a true 1,25).
  const lift = high.days && a.shortages ? (high.hits / high.days) / (a.shortages / a.productDays) : null;
  const signals = a.signals ?? [];
  const opt = (v?: number) => (v != null ? pct(v) : "—");
  return (
    <div className="flex flex-col gap-4">
      <StatGrid className="rounded-[6px] border md:grid-cols-3">
        <Stat
          label="Alertes « élevé » suivies d'une rupture" value={a.precisionHigh != null ? pct(a.precisionHigh) : "—"}
          hint={`${high.hits} sur ${fmtNumber(high.days)} · au hasard : ${a.baseRate != null ? pct(a.baseRate) : "—"}`}
        />
        <Stat
          label="Ruptures annoncées la veille (élevé ou moyen)" value={a.recall != null ? pct(a.recall) : "—"}
          hint={`${a.shortages} ruptures en ${fmtNumber(a.weeks)} semaines · « élevé » seul : ${a.recallHigh != null ? pct(a.recallHigh) : "—"}`}
        />
        <Stat
          label="Fausses alertes « élevé » par semaine" value={a.falseHighPerWeek != null ? fmtNumber(a.falseHighPerWeek) : "—"}
          hint={a.falseMediumPerWeek != null ? `plus ${fmtNumber(a.falseMediumPerWeek)} « moyen » sans rupture` : undefined}
        />
      </StatGrid>
      {signals.length ? (
        <TableFrame>
          <Table>
            <THead>
              <TR>
                <TH>Chaque signal, seul</TH>
                <TH align="right">Alertes</TH>
                <TH align="right">Justes</TH>
                <TH align="right">Précision</TH>
                <TH align="right">Rappel</TH>
                <TH align="right">Fausses / sem.</TH>
                <TH align="right">Produit commandé : précision</TH>
                <TH align="right">Fausses / sem.</TH>
              </TR>
            </THead>
            <TBody>
              {signals.map((s) => {
                const known = s.signal === "known";
                return (
                  <TR key={s.signal} selected={known}>
                    <TD className={known ? "whitespace-normal font-medium" : "whitespace-normal"}>{s.label}</TD>
                    <TD numeric>{fmtNumber(s.alerts)}</TD>
                    <TD numeric>{s.hits}</TD>
                    <TD numeric>{opt(s.precision)}</TD>
                    <TD numeric>{opt(s.recall)}</TD>
                    <TD numeric>{s.falsePerWeek != null ? fmtNumber(s.falsePerWeek) : "—"}</TD>
                    <TD numeric>{opt(s.precisionOrdered)}</TD>
                    <TD numeric>{s.falsePerWeekOrdered != null ? fmtNumber(s.falsePerWeekOrdered) : "—"}</TD>
                  </TR>
                );
              })}
            </TBody>
          </Table>
        </TableFrame>
      ) : null}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <TableFrame>
          <Table>
            <THead>
              <TR>
                <TH>Ce qu'étaient les ruptures, vu après coup</TH>
                <TH align="right">Ruptures</TH>
                <TH align="right">Annoncées</TH>
              </TR>
            </THead>
            <TBody>
              {a.causes.map((c) => (
                <TR key={c.cause}>
                  <TD className="whitespace-normal">{c.label}</TD>
                  <TD numeric>{c.shortages}</TD>
                  <TD numeric>{c.announced}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </TableFrame>
        <TableFrame>
          <Table>
            <THead>
              <TR>
                <TH>Déclencheur des alertes « élevé »</TH>
                <TH align="right">Alertes</TH>
                <TH align="right">Suivies d'une rupture</TH>
              </TR>
            </THead>
            <TBody>
              {a.triggers.map((t) => (
                <TR key={t.trigger}>
                  <TD className="whitespace-normal">{t.label}</TD>
                  <TD numeric>{fmtNumber(t.alerts)}</TD>
                  <TD numeric>{t.hits}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </TableFrame>
      </div>
      <p className="text-[13px] leading-[1.5] text-secondary-foreground">
        La prévision de la demande marche ; les alertes de la veille ne prédisent pas les ruptures. Les alertes « élevé » ne sont justes que
        {lift != null ? ` ${fmtNumber(Math.round(lift * 10) / 10)} fois` : ""} plus souvent que le taux de rupture, et aucun signal seul ne fait nettement mieux :
        la plupart des ruptures ne se voient pas la veille ({cause.enough?.shortages ?? 0} sur {a.shortages} avec un stock total suffisant, un manque sur une ligne ;
        {" "}{cause.partial?.shortages ?? 0} par une livraison incomplète, découverte à la réception dans la nuit).
        Au téléphone, l'agent ne parle donc que des ruptures connues (stock à zéro, rupture du fournisseur, arrivages effondrés des produits livrés presque tous les jours),
        jamais de la seule prévision, qui reste ici, au chat et aux commandes vocales des salariés.
      </p>
      <p className="text-[12px] text-muted-foreground">
        Pour chaque produit actif et chaque jour de livraison du {fmtDate(a.from)} au {fmtDate(a.to)} ({fmtNumber(a.productDays)} produits × jours), le niveau que le moteur aurait donné
        la veille, avec l'ERP tel qu'il était à 4 h ce jour-là (commandes déjà passées, stock, commandes fournisseurs envoyées, ruptures déclarées), comparé à ce qui s'est passé.
        Rupture = une ligne livrée préparée à moins de 50 % de la quantité commandée. « Produit commandé » : seulement les jours où un client l'a commandé
        ({a.orderedDays != null ? fmtNumber(a.orderedDays) : "—"} produits × jours, {opt(a.baseRateOrdered)} de ruptures), les seuls où l'agent pourrait en parler.
        « Livrés presque tous les jours » : reçus au moins 9 jours de livraison sur 10 sur les 3 derniers mois.
      </p>
    </div>
  );
}

// ───────── Block 6 ─────────

export function Reliability({ data }: { data: ForecastBacktest }) {
  const best = data.methods.find((m) => m.method === data.best.method);
  const firstDay = best?.errors.find((e) => e.horizon === 1)?.wmape ?? data.best.wmape;
  return (
    <div className="flex flex-col gap-4">
      <StatGrid className="rounded-[6px] border md:grid-cols-3">
        <Stat label="Erreur sur un jour (lendemain)" value={pct(firstDay)} hint={`${best?.label ?? ""}`} />
        <Stat label="Erreur sur le total de 6 jours" value={pct(data.weekTotal.model)} hint={`contre ${pct(data.weekTotal.lastWeek)} en reprenant la semaine précédente`} />
        <Stat label="Jours dans la fourchette 10–90 %" value={data.intervalCoverage != null ? pct(data.intervalCoverage) : "—"} hint="visé : 80 %" />
      </StatGrid>
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <TableFrame>
          <Table>
            <THead>
              <TR>
                <TH>Méthode</TH>
                {data.horizons.map((h) => <TH key={h.horizon} align="right">{h.label}</TH>)}
              </TR>
            </THead>
            <TBody>
              {data.methods.map((m) => {
                const isBest = m.method === data.best.method;
                return (
                  <TR key={m.method} selected={isBest}>
                    <TD className={isBest ? "font-medium" : undefined}>{m.label}{isBest ? " ★" : ""}</TD>
                    {data.horizons.map((h) => {
                      const e = m.errors.find((x) => x.horizon === h.horizon);
                      return <TD key={h.horizon} numeric align="right" className={isBest ? "font-medium" : undefined}>{e ? pct(e.wmape) : "—"}</TD>;
                    })}
                  </TR>
                );
              })}
            </TBody>
          </Table>
        </TableFrame>
        <BacktestBars data={data} />
      </div>
      <p className="text-[13px] leading-[1.5] text-secondary-foreground">
        Sur un jour donné, le modèle se trompe en moyenne de {Math.round(firstDay)} % ; sur le total de la semaine, de {Math.round(data.weekTotal.model)} %.
        C'est mieux que de reprendre la semaine passée, mais un jour isolé reste incertain : d'où la fourchette « jusqu'à X » affichée partout.
      </p>
      <p className="text-[12px] text-muted-foreground">
        Mesure : erreur absolue totale / demande totale (WMAPE). Entraînement jusqu'au {fmtDate(data.trainEnd)}, test du {fmtDate(data.testStart)} au {fmtDate(data.testEnd)},
        sur les {data.products.length} produits les plus commandés. Le total de 6 jours additionne les modèles de chaque horizon.
      </p>
    </div>
  );
}

function BacktestBars({ data }: { data: ForecastBacktest }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<{ m: number; h: number } | null>(null);
  const H = 230;
  const PAD = { top: 10, bottom: 46, left: 38, right: 4 };
  const all = data.methods.flatMap((m) => m.errors.map((e) => e.wmape));
  const max = niceMax(Math.max(...all, 1));
  const innerW = Math.max(0, width - PAD.left - PAD.right);
  const innerH = H - PAD.top - PAD.bottom;
  const step = data.methods.length ? innerW / data.methods.length : 0;
  const nH = data.horizons.length;
  const barW = Math.max(4, Math.min(18, (step * 0.7) / nH));
  const y = (v: number) => PAD.top + innerH * (1 - v / max);
  const hv = hover ? { m: data.methods[hover.m], e: data.methods[hover.m].errors[hover.h] } : null;
  return (
    <div className="flex flex-col gap-2">
      <div ref={ref} className="relative w-full" style={{ height: H }} onMouseLeave={() => setHover(null)}>
        {width > 0 ? (
          <svg width={width} height={H} role="img" aria-label="Erreur par méthode et par horizon" className="block">
            {[0, max / 2, max].map((t) => (
              <g key={t}>
                <line x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} stroke="hsl(var(--border))" strokeDasharray={t ? "2 3" : undefined} />
                <text x={PAD.left - 5} y={y(t)} dy="0.32em" textAnchor="end" className="num fill-muted-foreground text-[10.5px]">{Math.round(t)} %</text>
              </g>
            ))}
            {data.methods.map((m, i) => {
              const isBest = m.method === data.best.method;
              const gx = PAD.left + i * step + step / 2;
              const x0 = gx - (nH * (barW + 2)) / 2;
              return (
                <g key={m.method}>
                  {isBest ? <rect x={PAD.left + i * step + 2} y={PAD.top} width={step - 4} height={innerH} fill="hsl(var(--row-selected))" rx={3} /> : null}
                  {m.errors.map((e, k) => (
                    <g key={e.horizon} onMouseEnter={() => setHover({ m: i, h: k })}>
                      <rect x={x0 + k * (barW + 2)} y={y(e.wmape)} width={barW} height={Math.max(0, PAD.top + innerH - y(e.wmape))} rx={2}
                        fill={isBest ? "hsl(var(--primary))" : C_H} fillOpacity={(hover && (hover.m !== i || hover.h !== k) ? 0.5 : 1) * H_OPACITY[k % 3]} />
                      <rect x={x0 + k * (barW + 2) - 1} y={PAD.top} width={barW + 2} height={innerH} fill="transparent" />
                    </g>
                  ))}
                  {(AXIS_LABEL[m.method] ?? [m.label.slice(0, 22), ""]).map((part, k) => (
                    <text key={k} x={gx} y={H - 30 + k * 12} textAnchor="middle" className={isBest ? "fill-foreground text-[10.5px] font-medium" : "fill-muted-foreground text-[10.5px]"}>
                      {part}
                    </text>
                  ))}
                  {isBest ? <text x={gx} y={H - 4} textAnchor="middle" className="fill-foreground text-[10.5px] font-medium">★ meilleure</text> : null}
                </g>
              );
            })}
          </svg>
        ) : null}
        {hv && hover ? (
          <ChartTooltip container={ref} anchor={{ x: PAD.left + hover.m * step + step / 2 - (nH * (barW + 2)) / 2 + hover.h * (barW + 2), y: y(hv.e.wmape), w: barW }}>
            <div className="font-medium">{hv.m.label}</div>
            <TipRow label={`Erreur · ${data.horizons[hover.h]?.label ?? ""}`} value={pct(hv.e.wmape)} />
          </ChartTooltip>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 pl-9">
        {data.horizons.map((h, k) => (
          <LegendItem key={h.horizon} swatch={<Swatch color={C_H} className={["", "opacity-60", "opacity-30"][k % 3]} />}>{h.label}</LegendItem>
        ))}
        <span className="text-[11.5px] text-muted-foreground">Plus bas = meilleur.</span>
      </div>
    </div>
  );
}
