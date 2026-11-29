/** Prévisions — shortage risk per product and delivery day (apps/backend/app/services/forecast.py).
 *  Tab « Risques »: 1. risk cards · 2. heatmap products × days · 3. demand / forecast / disponible of one product ·
 *  4. its seasonality. Tab « Méthode » (for the jury): 5. why shortages happen · 6. model reliability (backtest) ·
 *  7. the alerts replayed the day before (precision, recall, false alerts per week).
 *  Vocabulary: « disponible » = stock + confirmed arrivals · « demande prévue » = forecast, band « jusqu'à X » ·
 *  « arrivage » = supplier delivery. Default product = the riskiest one (first card). */
import { useEffect, useMemo, useRef } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, TrendingUp } from "lucide-react";
import type { ShortageOutlookItem } from "./types";
import { parseDate } from "@/lib/format";
import { useForecastBacktest, useForecastShortages, useMeta, useProductForecast } from "./queries";
import { useUrlState } from "@/lib/url-state";
import {
  DatePicker, EmptyState, ErrorState, Page, PageBody, PageHeader, Section, Select, Skeleton, Stat, StatGrid, StatusDot, Tabs,
} from "@/ui";
import { coverageText, LEVEL_LABEL, LEVEL_TONE, qty } from "./chart-utils";
import { DemandChart } from "./demand-chart";
import { AlertsReplay, Reliability, ShortageCauses } from "./method-charts";
import { RiskCards } from "./risk-cards";
import { RiskHeatmap } from "./risk-heatmap";
import { Seasonality } from "./seasonality-chart";

type Tab = "risks" | "method";
const TABS: { id: Tab; label: string }[] = [{ id: "risks", label: "Risques" }, { id: "method", label: "Méthode" }];
const HORIZONS = [{ value: "7", label: "7 jours de livraison" }, { value: "14", label: "14 jours de livraison" }];

const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function addDeliveryDays(iso: string, n: number) {
  const d = parseDate(iso);
  let left = n;
  while (left > 0) {
    d.setDate(d.getDate() + 1);
    if (d.getDay() !== 0) left--;
  }
  return isoDay(d);
}

export default function ForecastPage() {
  const [tab, setTab] = useUrlState("tab", "risks");
  const [date, setDate] = useUrlState("date", "");
  const [horizon, setHorizon] = useUrlState("horizon", "7");
  const [product, setProduct] = useUrlState("product", "");
  const { data: meta } = useMeta();
  const today = meta?.today;
  const params = useMemo(() => ({ date: date || undefined, horizon: Number(horizon) || 7 }), [date, horizon]);
  const outlook = useForecastShortages(params);
  const items = outlook.data?.items ?? [];
  const selected = product || items[0]?.productId;
  const productQ = useProductForecast(selected, { date: date || undefined, horizon: Number(horizon) || 7 });
  const detailRef = useRef<HTMLDivElement>(null);
  const pick = (id: string, scroll = false) => {
    setProduct(id);
    if (scroll) requestAnimationFrame(() => detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };

  const productOptions = useMemo(
    () => [...items].sort((a, b) => a.productName.localeCompare(b.productName, "fr"))
      .map((i) => ({ value: i.productId, label: `${i.productName} · ${LEVEL_LABEL[i.worstLevel].toLowerCase()}` })),
    [items],
  );
  const min = today ? addDeliveryDays(today, 1) : undefined;
  const max = today ? addDeliveryDays(today, 14) : undefined;
  // A ?date= that became past (data reset, new business day) falls back to the next delivery day.
  useEffect(() => {
    if (date && min && date < min) setDate("");
  }, [date, min, setDate]);
  // Row 2 (FilterBar, DESIGN.md): first delivery day, horizon, product of blocks 3–4.
  const filters = tab === "risks" ? (
    <>
      <span className="text-[12px] text-muted-foreground">À partir du</span>
      <DatePicker
        size="sm" value={date || outlook.data?.date || min} onChange={setDate} min={min} max={max}
        presets={min ? [{ label: "Demain", value: min }] : false} className="w-[150px]"
      />
      <Select size="sm" value={horizon} onChange={setHorizon} options={HORIZONS} className="w-[180px]" />
      <span className="ml-2 text-[12px] text-muted-foreground">Produit</span>
      <Select size="sm" value={selected ?? ""} onChange={(v) => pick(v)} options={productOptions} placeholder="Produit" filterable className="w-[300px] min-w-0" />
    </>
  ) : null;

  return (
    <Page>
      <PageHeader
        title="Prévisions"
        tabs={<Tabs<Tab> value={(tab as Tab) || "risks"} onChange={setTab} items={TABS} />}
        filters={filters}
      />
      <PageBody flush>
        {tab === "method" ? <MethodTab /> : outlook.isError && !outlook.data ? (
          <ErrorState message="Prévisions indisponibles : l'API ne répond pas." onRetry={() => outlook.refetch()} />
        ) : (
          <div className="flex flex-col gap-7 px-5 py-5">
            <Section title={`Risques des ${outlook.data?.horizon ?? horizon} prochains jours de livraison`} count={items.filter((i) => i.worstLevel !== "low").length || undefined}>
              {outlook.data ? <RiskCards items={items} selected={selected} onPick={(id) => pick(id, true)} /> : <Skeleton className="h-[132px] w-full" />}
            </Section>
            <Section title="Carte des risques · produits × jours">
              {outlook.data ? <RiskHeatmap outlook={outlook.data} selected={selected} onPick={(id) => pick(id, true)} /> : <Skeleton className="h-[220px] w-full" />}
            </Section>
            <div ref={detailRef} className="scroll-mt-4">
              <ProductBlock item={items.find((i) => i.productId === selected)} query={productQ} />
            </div>
          </div>
        )}
      </PageBody>
    </Page>
  );
}

function ProductBlock({ item, query }: { item?: ShortageOutlookItem; query: ReturnType<typeof useProductForecast> }) {
  const data = query.data;
  if (!data) return query.isError ? <ErrorState message="Prévision du produit indisponible." onRetry={() => query.refetch()} /> : <Skeleton className="h-[360px] w-full" />;
  const r = data.risk;
  const unit = data.product.unit;
  const worst = item?.days.find((d) => d.date === item.worstDate);
  const riskDay = data.days.find((d) => d.date === r.date);
  const dayLabel = (iso: string) => parseDate(iso).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" });
  return (
    <div className="flex flex-col gap-7">
      <Section
        title={`${data.product.name} · demande, prévision et disponible`}
        actions={
          <Link to={`/products/${data.product.id}`} className="inline-flex items-center gap-1 rounded-[3px] text-[12px] text-muted-foreground transition-colors hover:text-foreground">
            Ouvrir la fiche <ArrowUpRight size={13} strokeWidth={1.75} />
          </Link>
        }
      >
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_260px]">
          <div className="min-w-0 rounded-[6px] border border-border bg-card px-3 pb-2 pt-3">
            <DemandChart data={data} />
          </div>
          <div className="flex flex-col rounded-[6px] border border-border bg-card">
            <StatGrid className="grid-cols-1 divide-x-0 divide-y border-b-0 md:grid-cols-1">
              <Stat
                label={`Risque · ${dayLabel(r.date)}`}
                value={<StatusDot tone={LEVEL_TONE[r.level]} label={LEVEL_LABEL[r.level]} className="text-[15px] font-semibold" />}
                hint={r.reason}
              />
              <Stat label={r.supplyAssumed ? "Disponible (supposé)" : "Disponible"} value={qty(r.supply, unit)} hint="Stock + arrivages confirmés" />
              <Stat label="Demande prévue" value={qty(r.forecast, unit)} hint={`jusqu'à ${qty(r.high, unit)} · déjà commandé ${qty(r.ordered, unit)}`} />
              {riskDay ? (
                <Stat
                  label={`Arrivage du ${dayLabel(riskDay.date)}`} value={qty(riskDay.arrivals, unit)}
                  hint={riskDay.supplyAssumed ? "Supposé : pas encore commandé au fournisseur" : riskDay.arrivals > 0 ? "Commande fournisseur envoyée" : "Aucune commande fournisseur envoyée"}
                />
              ) : null}
              {r.pendingOrders[0] ? (
                <Stat label="Commande en attente de confirmation" value={qty(r.pendingOrders[0].qty, unit)} hint="Non comptée dans le disponible" />
              ) : r.nextArrival && !r.nextArrival.supplyAssumed ? (
                <Stat label="Prochain arrivage" value={qty(r.nextArrival.qty, unit)} hint={parseDate(r.nextArrival.date).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })} />
              ) : null}
              <Stat label="Jours de rupture (3 ans)" value={data.shortageDays} hint={worst ? `Pire jour de la période : ${coverageText(worst.supply, worst.forecast, worst.high, unit, worst.supplyAssumed)}` : undefined} />
            </StatGrid>
          </div>
        </div>
      </Section>
      <Section title={`Saisonnalité · ${data.product.name}`}>
        <div className="rounded-[6px] border border-border bg-card px-3 pb-2 pt-3">
          <Seasonality data={data} />
        </div>
      </Section>
    </div>
  );
}

function MethodTab() {
  const { data, isError, refetch } = useForecastBacktest();
  if (isError && !data) return <ErrorState message="Backtest indisponible." onRetry={() => refetch()} />;
  if (data === undefined) return <div className="px-5 py-5"><Skeleton className="h-[420px] w-full" /></div>;
  if (!data?.methods.length) return <EmptyState icon={TrendingUp} title="Pas assez d'historique pour mesurer le modèle" />;
  return (
    <div className="flex flex-col gap-8 px-5 py-5">
      <Section title="Les jours de rupture · poissons de roche, 3 ans">
        <ShortageCauses data={data} />
      </Section>
      <Section title="Fiabilité du modèle · backtest sur 6 mois">
        <Reliability data={data} />
      </Section>
      {data.alerts ? (
        <Section title="Les alertes rejouées la veille · 6 mois">
          <AlertsReplay alerts={data.alerts} />
        </Section>
      ) : null}
    </div>
  );
}
