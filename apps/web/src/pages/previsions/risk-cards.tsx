/** Block 1 — « Risques des N prochains jours »: one card per product at risk, riskiest first. Click = choose the product. */
import { useState } from "react";
import type { ShortageOutlookItem } from "./types";
import { cn } from "@/lib/cn";
import { fmtDate } from "@/lib/format";
import { Button, StatusDot } from "@/ui";
import { coverageText, LEVEL_LABEL, LEVEL_TONE, qty } from "./chart-utils";

/** The worst day of the period: what the card describes. */
export function worstDay(item: ShortageOutlookItem) {
  return item.days.find((d) => d.date === item.worstDate) ?? item.days[0];
}

export function RiskCards({ items, selected, onPick }: { items: ShortageOutlookItem[]; selected?: string; onPick: (id: string) => void }) {
  const [showAll, setShowAll] = useState(false);
  const atRisk = items.filter((i) => i.worstLevel !== "low");
  const calm = items.length - atRisk.length;
  const shown = showAll ? items : atRisk;
  return (
    <div className="flex flex-col gap-2">
      {shown.length ? (
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {shown.map((item) => <RiskCard key={item.productId} item={item} active={item.productId === selected} onPick={onPick} />)}
        </div>
      ) : (
        <div className="rounded-[6px] border border-border bg-card px-3 py-4 text-[13px] text-muted-foreground">Aucun produit à risque sur la période.</div>
      )}
      {calm > 0 ? (
        <div>
          <Button size="sm" variant="ghost" onClick={() => setShowAll((v) => !v)}>
            {showAll ? "Masquer les produits sans alerte" : `Afficher les ${calm} produits sans alerte`}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function RiskCard({ item, active, onPick }: { item: ShortageOutlookItem; active: boolean; onPick: (id: string) => void }) {
  const day = worstDay(item);
  const pending = item.pendingOrders[0];
  const next = item.nextArrival && !item.nextArrival.supplyAssumed ? item.nextArrival : undefined;
  return (
    <button
      type="button"
      onClick={() => onPick(item.productId)}
      className={cn(
        "flex min-w-0 flex-col gap-1.5 rounded-[6px] border bg-card px-3 py-2.5 text-left transition-colors hover:border-border-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/70",
        active ? "border-ring/60 bg-row-selected/40" : "border-border",
      )}
    >
      <div className="flex items-center gap-2">
        <StatusDot tone={LEVEL_TONE[item.worstLevel]} label={LEVEL_LABEL[item.worstLevel]} />
        <span className="text-[12px] text-muted-foreground">· {fmtDate(item.worstDate)}</span>
      </div>
      <div className="truncate text-[13px] font-medium">{item.productName}</div>
      <div className="num text-[12.5px] text-secondary-foreground">
        {coverageText(day.supply, day.forecast, day.high, item.unit, day.supplyAssumed)}
      </div>
      <p className="line-clamp-2 text-[12px] leading-[1.45] text-muted-foreground" title={item.worstReason}>{item.worstReason}</p>
      {pending ? (
        <div className="text-[11.5px] text-muted-foreground">
          <span className="rounded-[3px] border border-border bg-muted px-1.5 py-px">Commande de {qty(pending.qty, item.unit)} en attente de confirmation</span>
        </div>
      ) : next ? (
        <div className="num text-[11.5px] text-muted-foreground">Arrivage de {qty(next.qty, item.unit)} {fmtDate(next.date)}</div>
      ) : null}
    </button>
  );
}
