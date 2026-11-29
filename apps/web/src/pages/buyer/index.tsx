import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { BuyerBasket, BuyerOffer, BuyerProduct, OrderReview } from "@kit/shared";
import { Button, DateLabel, Field, Input, Money, Page, PageBody, PageHeader, Qty, SearchInput, Select, Section, SidePanel } from "@/ui";
import { categoryLabel } from "@/lib/labels";
import { useDebounced } from "@/lib/url-state";

async function request<T>(token: string, path: string, method = "GET", data?: unknown): Promise<T> {
  const response = await fetch("/api/buyer/" + path, { method, cache: "no-store",
    headers: { Authorization: "Bearer " + token, "Content-Type": "application/json", "x-actor": "user" },
    body: data === undefined ? undefined : JSON.stringify(data) });
  if (!response.ok) throw new Error((await response.json()).error?.message || "Service indisponible.");
  return response.json();
}

export default function BuyerPage() {
  const [token] = useState(() => window.location.hash.slice(1));
  const cache = useQueryClient();
  const key = ["buyer", token] as const;
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [availability, setAvailability] = useState("");
  const [amount, setAmount] = useState("1");
  const [selected, setSelected] = useState<BuyerProduct>();
  const [reviewOpen, setReviewOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [callbackId] = useState(() => crypto.randomUUID());
  const [requested, setRequested] = useState(false);
  const q = useDebounced(search, 180);
  const qty = Number(amount.replace(",", "."));
  const amountForQuote = useDebounced(qty, 180);
  const basket = useQuery({ queryKey: [...key, "basket"], queryFn: () => request<BuyerBasket>(token, "basket"), retry: false });
  const editing = basket.data?.status === "draft";
  const products = useQuery({ queryKey: [...key, "products", q, amountForQuote], enabled: editing && amountForQuote > 0,
    queryFn: () => request<BuyerProduct[]>(token, "products?" + new URLSearchParams({ q, qty: String(amountForQuote) })) });
  const visible = products.data?.filter((p) => (!category || p.category === category) &&
    (!availability || (availability === "available" ? p.available >= amountForQuote : p.available < amountForQuote)));
  const categories = Array.from(new Set([...(category ? [category] : []), ...(products.data ?? []).map((p) => p.category)]));
  const product = products.data?.find((p) => p.id === selected?.id);
  const offer = useQuery({ queryKey: [...key, "offer", selected?.id, amountForQuote],
    enabled: !!product && product.available < amountForQuote,
    queryFn: () => request<BuyerOffer>(token, `offer/${selected!.id}?qty=${amountForQuote}`) });
  const review = useQuery({ queryKey: [...key, "review"], enabled: reviewOpen && editing, staleTime: 0,
    queryFn: () => request<OrderReview>(token, "review") });
  const write = useMutation({ mutationFn: async (action: { path: string; method: string; body?: unknown; feedback: string }) => {
    const next = await request<BuyerBasket>(token, action.path, action.method, action.body);
    return { next, feedback: action.feedback };
  }, onSuccess: ({ next, feedback }) => { cache.setQueryData([...key, "basket"], next); setMessage(feedback); setSelected(undefined); setReviewOpen(false); void cache.invalidateQueries({ queryKey: key }); },
  onError: (err: Error) => { setMessage(err.message); void cache.invalidateQueries({ queryKey: key }); } });
  const callback = useMutation({ mutationFn: () => request(token, "callback/" + callbackId, "POST"),
    onSuccess: () => { setRequested(true); setMessage("Votre demande de rappel est enregistrée."); }, onError: (e: Error) => setMessage(e.message) });

  useEffect(() => {
    if (!token) return;
    const stop = new AbortController();
    let retry: ReturnType<typeof setTimeout>;
    const listen = async () => {
      try {
        const res = await fetch("/api/buyer/stream", { headers: { Authorization: "Bearer " + token }, signal: stop.signal });
        if (res.status === 403) { void cache.invalidateQueries({ queryKey: ["buyer", token] }); return; }
        if (!res.ok || !res.body) throw new Error();
        const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
        let pending = "";
        for (;;) {
          const frame = await reader.read();
          if (frame.done) break;
          pending += frame.value;
          const end = pending.lastIndexOf("\n\n");
          if (end >= 0) {
            if (pending.slice(0, end).includes("event:")) void cache.invalidateQueries({ queryKey: ["buyer", token] });
            pending = pending.slice(end + 2);
          }
        }
      } catch { /* The next connection refreshes the basket. */ }
      if (!stop.signal.aborted) retry = setTimeout(listen, 2500);
    };
    void listen();
    return () => { stop.abort(); clearTimeout(retry); };
  }, [cache, token]);

  const add = (p: BuyerProduct, substituteFor?: string) => write.mutate({ path: "lines", method: "POST",
    body: { productId: p.id, unit: p.unit, qty, substituteFor }, feedback: `${p.name} ajouté au panier.` });
  const b = basket.data;
  const status = { draft: "Brouillon", confirmed: "Confirmée", prepared: "Préparée", delivered: "Livrée", invoiced: "Facturée", cancelled: "Annulée" };
  return <Page className="mx-auto w-full max-w-4xl"><PageHeader title="Mon panier" meta={b?.client} />
    <PageBody><div className="space-y-5">
      {basket.isError ? <p role="alert">{basket.error.message}</p> : !b ? <p>Chargement du panier…</p> : <>
        <Section title={b.number}><div className="space-y-3 p-3">
          <p>{b.client} · Livraison le <DateLabel date={b.deliveryDate} /> · {status[b.status as keyof typeof status]}</p>
          {b.lines.length === 0 && <p>Votre panier est vide.</p>}
          {b.lines.map((l) => <div key={l.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-border py-2">
            <strong>{l.name}</strong><span><Qty value={l.qty} unit={l.unit} /> · <Money value={l.unitPrice} /> HT par unité</span>
            {editing && <Button size="sm" aria-label={`Retirer ${l.name}`} disabled={write.isPending} onClick={() => write.mutate({ path: "lines/" + l.id, method: "DELETE", feedback: "Ligne retirée." })}>Retirer</Button>}
          </div>)}
          <p>Total HT <Money value={b.totalHt} /> · Total TTC <Money value={b.totalTtc} /></p>
          {editing && <Button variant="primary" disabled={!b.lines.length || write.isPending} onClick={() => { setMessage(""); setReviewOpen(true); }}>Vérifier ma commande</Button>}
          <Button className="ml-2" disabled={requested || callback.isPending} loading={callback.isPending} onClick={() => callback.mutate()}>{requested ? "Rappel enregistré" : "Demander un rappel"}</Button>
        </div></Section>
        {editing && <Section title="Catalogue pour cette livraison"><div className="space-y-3 p-3">
          <div className="flex flex-wrap gap-2">
            <SearchInput value={search} onChange={setSearch} placeholder="Produit ou référence…" />
            <Select aria-label="Famille de produits" value={category} onChange={setCategory} options={[{value:"",label:"Toutes les familles"}, ...categories.map((id) => ({value:id,label:categoryLabel(id)}))]} />
            <Select aria-label="Disponibilité" value={availability} onChange={setAvailability} options={[{value:"",label:"Tout le catalogue"},{value:"available",label:"Livrables"},{value:"short",label:"Quantité indisponible"}]} />
          </div>
          {products.isError ? <Button onClick={() => products.refetch()}>Catalogue indisponible · Réessayer</Button> : visible?.length === 0 ? <p>Aucun produit pour ces critères.</p> : visible?.map((p) => <div key={p.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-border py-2">
            <div><strong>{p.name}</strong><p>{p.available > 0 ? <><Qty value={p.available} unit={p.unit} /> livrables</> : "Rupture"} · <Money value={p.price} /> HT par unité</p></div>
            <Button aria-label={(p.available > 0 ? "Choisir " : "Voir les alternatives pour ") + p.name} onClick={() => { setMessage(""); setAmount("1"); setSelected(p); }}>{p.available > 0 ? "Choisir" : "Voir les alternatives"}</Button>
          </div>)}</div></Section>}
      </>}
      <p role="status">{message}</p>
    </div></PageBody>
    {selected && <SidePanel title={selected.name} onClose={() => setSelected(undefined)}><div className="space-y-3">
      <Field label="Quantité à commander"><Input aria-label="Quantité" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
      {!Number.isFinite(qty) || qty <= 0 ? <p>Entrez une quantité positive.</p> : product && qty === amountForQuote ? <>
        <p><Qty value={qty} unit={product.unit} /> · <Money value={product.price} /> HT par unité</p>
        {product.available >= qty ? <Button variant="primary" loading={write.isPending} onClick={() => add(product)}>Ajouter au panier</Button> :
          offer.isError ? <Button onClick={() => offer.refetch()}>Réessayer la vérification</Button> : !offer.data ? <p>Vérification…</p> : offer.data.requiresCallback ? <p>Votre établissement demande un appel avant tout remplacement.</p> :
          offer.data.alternatives.length === 0 ? <p>Aucune alternative livrable pour cette quantité.</p> : offer.data.alternatives.map((p) =>
            <div key={p.id}><strong>{p.name}</strong><p>{p.reason} · <Money value={p.price} /> HT par unité</p><Button disabled={write.isPending} onClick={() => add(p, product.id)}>Accepter ce remplacement</Button></div>)}
      </> : <p>Vérification…</p>}
      {write.isError && <p role="alert">{write.error.message}</p>}
    </div></SidePanel>}
    {reviewOpen && editing && <SidePanel title="Vérifier ma commande" onClose={() => setReviewOpen(false)}><div className="space-y-3">
      {review.isError ? <Button onClick={() => review.refetch()}>Vérification indisponible · Réessayer</Button> : !review.data ? <p>Vérification…</p> :
       <><p>{review.data.recap}</p>{review.data.issues.length ? <ul>{review.data.issues.map((i) => <li key={i}>{i}</li>)}</ul> :
         <Button variant="primary" disabled={review.isFetching} loading={write.isPending} onClick={() => write.mutate({ path:"confirm", method:"POST", body:{reviewToken:review.data!.reviewToken}, feedback:"Votre commande est confirmée." })}>Confirmer ma commande</Button>}</>}
      {write.isError && <p role="alert">{write.error.message}</p>}
    </div></SidePanel>}
  </Page>;
}
