/**
 * Salle des appels — outbound campaigns: N agents call N clients in parallel to clear stock that expires.
 * ERP: /api/campaigns/opportunities (what to clear). AI service: POST /ai/campaigns (start), GET /ai/campaigns/:id (poll).
 */
import { useEffect, useMemo, useState } from "react";
import { Studio } from "./studio";
import { Replay } from "./replay";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PhoneCall, PhoneOutgoing, Radio, Sparkles, Square, Timer, TrendingUp, Wallet } from "lucide-react";
import { cn } from "@/lib/cn";
import {
  Button, Dot, EmptyState, ErrorState, Money, Page, PageBody, PageHeader, Section, Segmented, SidePanel, Skeleton, Stat, StatGrid,
  type Tone,
} from "@/ui";

// ───────── types (AI service: apps/ai/app/services/campaigns.py · ERP: apps/backend/app/services/campaigns.py) ─────────

interface Opportunity {
  productId: string; name: string; unit: string; category: string; atRisk: number; expiresAt: string | null;
  free: number; price: number; cost: number; valueAtRisk: number; buyers: number;
}
interface Line { who: "agent" | "client" | "system"; text: string; at: number }
interface CallView {
  clientId: string; name: string; type: string; contact: string | null; contactRole: string | null; reason: string;
  orders90d: number; usualQty: number | null; suggestedQty: number; price: number; offerPrice: number; alreadyOrdered: number;
  jev: number | null; jevMs: number | null; status: CallStatus; orderId: string | null; orderNumber: string | null; qty: number;
  draftQty: number; amount: number; outcome: string | null; summary: string | null; turns: number; agentMs: number | null;
  durationS: number | null; tokens: { input: number; output: number; cacheRead: number }; last: string | null;
  transcript?: Line[]; tools?: { name: string; ok?: boolean; ms?: number; args?: Record<string, unknown> }[]; preferences?: string;
}
type CallStatus = "queued" | "ringing" | "talking" | "sold" | "declined" | "callback" | "no_answer" | "skipped" | "opposition" | "mauvais numéro" | "error";
interface CampaignView {
  id: string; status: "scoring" | "running" | "done" | "stopped" | "error"; error: string | null;
  product: { id: string; name: string; unit: string; price: number; cost: number; origin?: string | null; caliber?: string | null };
  discountPct: number; deliveryDate: string; atRisk: number; expiresAt: string | null; concurrency: number; reachable: number;
  createdAt: number; finishedAt: number | null; elapsedS: number;
  totals: {
    calls: number; live: number; done: number; sold: number; soldQty: number; revenue: number; callbacks: number;
    conversion: number | null; agentMsMedian: number | null; tokens: { input: number; output: number; cacheRead: number };
  };
  calls: CallView[];
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body?.error?.message || body?.detail || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}
const getOpportunities = () => fetch("/api/campaigns/opportunities").then((r) => json<Opportunity[]>(r));
const listCampaigns = () => fetch("/ai/campaigns").then((r) => json<CampaignView[]>(r));
const getCampaign = (id: string) => fetch(`/ai/campaigns/${id}`).then((r) => json<CampaignView>(r));
const startCampaign = (body: { productId: string; discountPct: number; maxCalls: number; concurrency: number; minute: number; dailyLimit: number }) =>
  fetch("/ai/campaigns", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).then((r) => json<CampaignView>(r));
const stopCampaign = (id: string) => fetch(`/ai/campaigns/${id}/stop`, { method: "POST" }).then((r) => json<CampaignView>(r));

// ───────── formatting ─────────

const UNIT: Record<string, string> = { kg: "kg", piece: "pc", box: "colis", dozen: "dz", liter: "L" };
const qty = (n: number, unit: string) => `${n.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} ${UNIT[unit] ?? unit}`;
const pct = (n: number | null | undefined) => (n == null ? "—" : `${Math.round(n * 100)} %`);
const day = (iso: string | null) =>
  iso ? new Date(`${iso}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" }) : "—";
const TYPE: Record<string, string> = {
  restaurant: "Restaurant", brasserie: "Brasserie", fishmonger: "Poissonnerie", supermarket: "GMS", canteen: "Collectivité",
  hotel: "Hôtel", caterer: "Traiteur",
};

const STATUS: Record<CallStatus, { label: string; tone: Tone; pulse?: boolean }> = {
  queued: { label: "En file", tone: "muted" },
  ringing: { label: "Ça sonne", tone: "violet", pulse: true },
  talking: { label: "En ligne", tone: "violet", pulse: true },
  sold: { label: "Vendu", tone: "success" },
  declined: { label: "Refus", tone: "muted" },
  callback: { label: "À rappeler", tone: "warning" },
  no_answer: { label: "Sans décision", tone: "muted" },
  opposition: { label: "Ne plus appeler", tone: "warning" },
  "mauvais numéro": { label: "Numéro incorrect", tone: "warning" },
  skipped: { label: "Appel écarté", tone: "muted" },
  error: { label: "Erreur", tone: "destructive" },
};
const CAMPAIGN_STATUS: Record<CampaignView["status"], { label: string; tone: Tone; pulse?: boolean }> = {
  scoring: { label: "Jev classe les clients", tone: "violet", pulse: true },
  running: { label: "Appels en cours", tone: "violet", pulse: true },
  done: { label: "Terminée", tone: "success" },
  stopped: { label: "Arrêtée", tone: "warning" },
  error: { label: "Erreur", tone: "destructive" },
};

// ───────── page ─────────

export default function CampaignsPage() {
  const qc = useQueryClient();
  const [productId, setProductId] = useState<string>("");
  const [discount, setDiscount] = useState("15");
  const [calls, setCalls] = useState("12");
  const [slot, setSlot] = useState("840");
  const [daily, setDaily] = useState("60");
  const [parallel, setParallel] = useState("8");
  const [campaignId, setCampaignId] = useState<string | null>(null);
  const [openCall, setOpenCall] = useState<string | null>(null);

  const opps = useQuery({ queryKey: ["campaign-opportunities"], queryFn: getOpportunities });
  const history = useQuery({ queryKey: ["campaigns"], queryFn: listCampaigns });
  useEffect(() => {
    if (!productId && opps.data?.length) setProductId(opps.data[0].productId);
  }, [opps.data, productId]);
  useEffect(() => {
    if (!campaignId && history.data?.length) setCampaignId(history.data[0].id);
  }, [history.data, campaignId]);

  const live = useQuery({
    queryKey: ["campaign", campaignId],
    queryFn: () => getCampaign(campaignId!),
    enabled: !!campaignId,
    refetchInterval: (q) => (q.state.data && ["scoring", "running"].includes(q.state.data.status) ? 700 : false),
  });
  const start = useMutation({
    mutationFn: startCampaign,
    onSuccess: (c) => {
      setCampaignId(c.id);
      setOpenCall(null);
      qc.setQueryData(["campaign", c.id], c);
      qc.invalidateQueries({ queryKey: ["campaigns"] });
    },
  });
  const stop = useMutation({ mutationFn: stopCampaign, onSuccess: (c) => qc.setQueryData(["campaign", c.id], c) });
  const campaign = live.data;
  const running = campaign && ["scoring", "running"].includes(campaign.status);
  useEffect(() => {
    if (campaign && !running) qc.invalidateQueries({ queryKey: ["campaign-opportunities"] });
  }, [campaign?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  const selected = opps.data?.find((o) => o.productId === productId);
  const detail = campaign?.calls.find((c) => c.clientId === openCall) ?? null;

  return (
    <Page>
      <PageHeader
        title="Salle des appels"
        icon={<PhoneOutgoing size={15} strokeWidth={1.75} />}
        meta={campaign ? <span className="flex items-center gap-1.5 text-[12px] text-muted-foreground">
          <Dot tone={CAMPAIGN_STATUS[campaign.status].tone} pulse={CAMPAIGN_STATUS[campaign.status].pulse} />
          {CAMPAIGN_STATUS[campaign.status].label}
        </span> : null}
        actions={running && campaign ? (
          <Button variant="danger" size="sm" loading={stop.isPending} onClick={() => stop.mutate(campaign.id)}>
            <Square size={12} strokeWidth={2} /> Arrêter les appels
          </Button>
        ) : null}
      />
      <PageBody className="space-y-5">
        <Studio lots={opps.data ?? []} productId={productId} setProduct={setProductId} />
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
          <Section title="Stock à écouler sous 48 h" count={opps.data?.length} bodyClassName="p-0">
            {opps.isError ? <ErrorState onRetry={() => opps.refetch()} /> : opps.isLoading ? <div className="space-y-2 p-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-8" />)}</div> :
              !opps.data?.length ? <EmptyState compact icon={Radio} title="Rien à écouler" description="Aucun lot livrable demain n'expire dans les 48 h." /> : (
                <div className="max-h-[248px] overflow-auto">
                  <table className="w-full text-[13px]">
                    <thead className="sticky top-0 bg-card text-[11.5px] text-muted-foreground">
                      <tr className="border-b border-border">
                        <th className="h-8 px-3 text-left font-medium">Produit</th>
                        <th className="px-3 text-right font-medium">À écouler</th>
                        <th className="px-3 text-left font-medium">DLC</th>
                        <th className="px-3 text-right font-medium">Valeur au coût</th>
                        <th className="px-3 text-right font-medium">Acheteurs 90 j</th>
                      </tr>
                    </thead>
                    <tbody>
                      {opps.data.slice(0, 12).map((o) => (
                        <tr key={o.productId} onClick={() => setProductId(o.productId)} aria-selected={o.productId === productId}
                          className={cn("h-[34px] cursor-pointer border-b border-border/70 hover:bg-muted/50", o.productId === productId && "bg-row-selected hover:bg-row-selected")}>
                          <td className="px-3 font-medium"><button type="button" aria-pressed={o.productId===productId} onClick={()=>setProductId(o.productId)}>{o.name}</button></td>
                          <td className="num px-3 text-right">{qty(o.atRisk, o.unit)}</td>
                          <td className="px-3 text-warning">{day(o.expiresAt)}</td>
                          <td className="num px-3 text-right"><Money value={o.valueAtRisk} /></td>
                          <td className="num px-3 text-right">{o.buyers}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
          </Section>

          <Section title="Lancer une campagne">
            <div className="space-y-3 p-3">
              <div>
                <div className="text-[13px] font-medium">{selected?.name ?? "Choisissez un produit"}</div>
                {selected && <div className="text-[12px] text-muted-foreground">
                  {qty(selected.atRisk, selected.unit)} à écouler · prix catalogue <Money value={selected.price} /> · coût <Money value={selected.cost} />
                </div>}
              </div>
              <Control label="Remise de campagne (validée par Nathalie)">
                <Segmented value={discount} onChange={setDiscount} options={["10", "15", "20", "25"].map((v) => ({ id: v, label: `-${v} %` }))} />
              </Control>
              <Control label="Clients à appeler">
                <Segmented value={calls} onChange={setCalls} options={["6", "12", "20", "30"].map((v) => ({ id: v, label: v }))} />
              </Control>
              <Control label="Créneau simulé · heure de Paris"><Segmented value={slot} onChange={setSlot} options={[{id:"600",label:"10 h"},{id:"840",label:"14 h"},{id:"1020",label:"17 h"}]}/></Control>
              <Control label="Plafond journalier · un contact par client"><Segmented value={daily} onChange={setDaily} options={["20","40","60"].map(id=>({id,label:id}))}/></Control>
              <Control label="Agents en parallèle">
                <Segmented value={parallel} onChange={setParallel} options={["4", "8", "12", "20"].map((v) => ({ id: v, label: v }))} />
              </Control>
              <p className="text-[12px] leading-5 text-muted-foreground">
                Simulation avec commandes ERP. Jev classe d’abord les clients (probabilité d'achat), puis chaque agent appelle, présente l'offre au prix du client
                moins la remise (jamais sous le coût + 3 %), et confirme la commande dans l'ERP au « oui » du client.
              </p>
              <Button variant="primary" className="w-full" disabled={!productId || !!running} loading={start.isPending}
                onClick={() => start.mutate({ productId, discountPct: Number(discount), maxCalls: Number(calls), concurrency: Number(parallel), minute:Number(slot), dailyLimit:Number(daily) })}>
                <PhoneCall size={14} strokeWidth={1.75} /> Lancer {calls} appels
              </Button>
              {start.isError && <p className="text-[12px] text-destructive">{(start.error as Error).message}</p>}
            </div>
          </Section>
        </div>

        {campaign ? <CampaignBoard campaign={campaign} onOpen={setOpenCall} openId={openCall} history={history.data ?? []} onPick={setCampaignId} /> :
          live.isError ? <ErrorState message="Campagne introuvable (le service IA a peut-être redémarré)." /> :
            <EmptyState icon={PhoneOutgoing} title="Aucune campagne lancée" description="Choisissez un lot à écouler et lancez les appels : les agents travaillent en parallèle, l'ERP se met à jour en direct." />}
      </PageBody>
      {detail && campaign && <CallPanel call={detail} campaign={campaign} onClose={() => setOpenCall(null)} />}
    </Page>
  );
}

function Control({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="flex flex-col gap-1"><span className="text-[12px] text-muted-foreground">{label}</span>{children}</div>;
}

// ───────── live board ─────────

function CampaignBoard({ campaign: c, onOpen, openId, history, onPick }: {
  campaign: CampaignView; onOpen: (id: string) => void; openId: string | null; history: CampaignView[]; onPick: (id: string) => void;
}) {
  const t = c.totals;
  const progress = c.atRisk > 0 ? Math.min(1, t.soldQty / c.atRisk) : 0;
  const order = useMemo(() => {
    const rank: Record<CallStatus, number> = { talking: 0, ringing: 1, sold: 2, callback: 3, declined: 4, no_answer: 5, error: 6, queued: 7, skipped: 8, opposition: 4, "mauvais numéro": 5 };
    return [...c.calls].sort((a, b) => rank[a.status] - rank[b.status]);
  }, [c.calls]);
  const tokens = t.tokens.input + t.tokens.output + t.tokens.cacheRead;
  return (
    <div className="space-y-5">
      <Section title={`${c.product.name} · -${c.discountPct} % · livraison ${day(c.deliveryDate)}`}
        actions={history.length > 1 ? <div className="flex flex-wrap gap-1">{history.slice(0, 6).map((h) => (
          <button key={h.id} type="button" onClick={() => onPick(h.id)}
            className={cn("rounded-[3px] border px-1.5 py-0.5 text-[11px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/70",
              h.id === c.id ? "border-border-hover bg-muted text-foreground" : "border-transparent text-muted-foreground hover:text-foreground")}>
            {h.product.name.split(" ").slice(0, 2).join(" ")} · {new Date(h.createdAt * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}
          </button>))}</div> : null}
        bodyClassName="p-0">
        <StatGrid>
          <Stat label="Agents en ligne" icon={Radio} value={<span className="flex items-center gap-2">{t.live}{t.live > 0 && <Dot tone="violet" pulse />}</span>}
            hint={`${t.done} / ${t.calls} appels terminés · ${c.concurrency} en parallèle`} tone={t.live ? "violet" : undefined} />
          <Stat label="Vendu" icon={TrendingUp} tone="success" value={qty(t.soldQty, c.product.unit)}
            hint={<span className="flex items-center gap-2">
              <span className="relative h-1.5 w-24 overflow-hidden rounded-full bg-muted"><span className="absolute inset-y-0 left-0 rounded-full bg-success transition-all" style={{ width: `${progress * 100}%` }} /></span>
              sur {qty(c.atRisk, c.product.unit)} à écouler
            </span>} />
          <Stat label="Chiffre d'affaires sauvé" icon={Wallet} value={<Money value={t.revenue} />} hint={`${t.sold} commande(s) confirmée(s)`} />
          <Stat label="Conversion" icon={Sparkles} value={pct(t.conversion)} hint={`${t.callbacks} rappel(s) pour l'équipe`} />
          <Stat label="Réponse agent (médiane)" icon={Timer} value={t.agentMsMedian ? `${(t.agentMsMedian / 1000).toFixed(1)} s` : "—"}
            hint={`${Math.round(c.elapsedS)} s de campagne · ${(tokens / 1000).toFixed(0)} k jetons (${pct(tokens ? t.tokens.cacheRead / tokens : null)} en cache)`} />
        </StatGrid>
      </Section>
      {c.status === "error" && <p className="text-[12px] text-destructive">{c.error}</p>}
      <div className="grid gap-3 [grid-template-columns:repeat(auto-fill,minmax(270px,1fr))]">
        {order.map((call) => <div className="grid gap-1" key={call.clientId}><CallCard call={call} unit={c.product.unit} active={call.clientId === openId} onOpen={() => onOpen(call.clientId)} /><Replay id={c.id+":"+call.clientId}/></div>)}
      </div>
    </div>
  );
}

function CallCard({ call, unit, active, onOpen }: { call: CallView; unit: string; active: boolean; onOpen: () => void }) {
  const s = STATUS[call.status];
  return (
    <button type="button" onClick={onOpen}
      className={cn("flex min-h-[132px] flex-col gap-2 rounded-[6px] border bg-card p-3 text-left transition-colors hover:border-border-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/70",
        active ? "border-ring" : "border-border", (call.status === "talking" || call.status === "ringing") && "border-violet/50")}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate text-[13px] font-medium">{call.name}</div>
          <div className="truncate text-[11.5px] text-muted-foreground">{TYPE[call.type] ?? call.type} · {call.contact ?? "—"}</div>
        </div>
        <span className="flex shrink-0 items-center gap-1.5 text-[12px]"><Dot tone={s.tone} pulse={s.pulse} />{s.label}</span>
      </div>
      <div className="flex items-center gap-2 text-[11.5px] text-muted-foreground">
        <span title="Probabilité d'achat estimée par Jev avant l'appel" className="flex items-center gap-1">
          <Sparkles size={11} strokeWidth={1.75} className="text-violet" />Jev {pct(call.jev)}
        </span>
        <span className="relative h-1 w-16 overflow-hidden rounded-full bg-muted"><span className="absolute inset-y-0 left-0 rounded-full bg-violet" style={{ width: `${(call.jev ?? 0) * 100}%` }} /></span>
        <span className="ml-auto num"><Money value={call.offerPrice} />/{UNIT[unit] ?? unit}</span>
      </div>
      <p className="line-clamp-2 text-[12px] leading-[18px] text-secondary-foreground">{call.last ?? (call.status === "queued" ? `Propose ${qty(call.suggestedQty, unit)} · ${call.reason}` : "…")}</p>
      {call.status === "sold" ? (
        <div className="mt-auto flex items-center justify-between text-[12px]"><span className="text-success">{qty(call.qty, unit)} vendus</span><Money value={call.amount} /></div>
      ) : call.summary && call.status !== "talking" ? (
        <div className="mt-auto truncate text-[11.5px] text-muted-foreground">{call.summary}</div>
      ) : null}
    </button>
  );
}

// ───────── one call ─────────

function CallPanel({ call, campaign, onClose }: { call: CallView; campaign: CampaignView; onClose: () => void }) {
  const s = STATUS[call.status];
  return (
    <SidePanel id="campaign-call" title={call.name} subtitle={<span className="flex items-center gap-1.5"><Dot tone={s.tone} pulse={s.pulse} />{s.label} · {call.contact}{call.contactRole ? ` (${call.contactRole})` : ""}</span>} onClose={onClose}>
      <div className="space-y-4 p-4 text-[13px]">
        <div className="grid grid-cols-2 gap-2 text-[12px]">
          <Info label="Jev (avant l'appel)" value={`${pct(call.jev)}${call.jevMs ? ` · ${call.jevMs} ms` : ""}`} />
          <Info label="Offre" value={<><Money value={call.offerPrice} /> au lieu de <Money value={call.price} /></>} />
          <Info label="Habitude" value={call.orders90d ? `${call.orders90d} cmd / 90 j · ${qty(call.usualQty ?? 0, campaign.product.unit)}` : call.reason} />
          <Info label="Réponse agent" value={call.agentMs ? `${(call.agentMs / 1000).toFixed(1)} s en moyenne · ${call.turns} tours` : "—"} />
          {call.orderId && call.orderNumber && <Info label="Commande ERP" value={<Link className="text-primary hover:underline" to={`/orders/${call.orderId}`}>{call.orderNumber}</Link>} />}
          {call.status === "sold" && <Info label="Vendu" value={<>{qty(call.qty, campaign.product.unit)} · <Money value={call.amount} /></>} />}
        </div>
        <Replay id={campaign.id+":"+call.clientId}/>
        {call.summary && <p className="rounded-[4px] border border-border bg-muted/40 p-2 text-[12px] leading-5">{call.summary}</p>}
        <div className="space-y-2">
          {(call.transcript ?? []).map((l, i) => l.who === "system" ? (
            <p key={i} className="text-center text-[11.5px] text-destructive">{l.text}</p>
          ) : (
            <div key={i} className={cn("flex", l.who === "agent" ? "justify-start" : "justify-end")}>
              <div className={cn("max-w-[85%] rounded-[6px] border px-2.5 py-1.5 leading-5",
                l.who === "agent" ? "border-violet/30 bg-violet/5" : "border-border bg-muted/50")}>
                <div className="mb-0.5 text-[10.5px] font-semibold uppercase tracking-[.08em] text-muted-foreground">{l.who === "agent" ? "Agent · Léa" : call.contact ?? "Client"}</div>
                {l.text}
              </div>
            </div>
          ))}
          {(call.status === "talking" || call.status === "ringing") && <p className="flex items-center gap-1.5 text-[12px] text-muted-foreground"><Dot tone="violet" pulse />En ligne…</p>}
        </div>
        {!!call.tools?.length && (
          <div>
            <div className="mb-1 text-[10.5px] font-semibold uppercase tracking-[.08em] text-muted-foreground">Actions dans l'ERP</div>
            <div className="flex flex-wrap gap-1">
              {call.tools.filter((t) => t.ok !== undefined).map((t, i) => (
                <span key={i} className={cn("rounded-[3px] border px-1.5 py-0.5 font-mono text-[11px]", t.ok ? "border-border text-secondary-foreground" : "border-destructive/40 text-destructive")}>
                  {t.name}{t.ms != null ? ` · ${t.ms} ms` : ""}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </SidePanel>
  );
}

function Info({ label, value }: { label: string; value: React.ReactNode }) {
  return <div className="rounded-[4px] border border-border px-2 py-1.5"><div className="text-[11px] text-muted-foreground">{label}</div><div className="num">{value}</div></div>;
}
