import { useState } from "react";
import { useNavigate } from "react-router-dom";
import type { ProductDetail } from "@kit/shared";
import { api } from "@/lib/api";
import { qk, useApiMutation, useClients, useOrders, useProductOffer } from "@/lib/queries";
import { useDebounced } from "@/lib/url-state";
import { Button, DateLabel, Field, Input, Money, Qty, Select, SidePanel } from "@/ui";

export function ProductBasket({ product, onClose }: { product: ProductDetail; onClose: () => void }) {
  const navigate = useNavigate();
  const clients = useClients();
  const [clientId, setClientId] = useState("");
  const [orderId, setOrderId] = useState("");
  const [amount, setAmount] = useState("1");
  const [saved, setSaved] = useState("");
  const qty = Number(amount.replace(",", "."));
  const settledQty = useDebounced(qty, 180);
  const drafts = useOrders({ status: "draft", clientId }, !!clientId);
  const clientDrafts = (drafts.data ?? []).filter((o) => o.clientId === clientId);
  const draft = clientDrafts.find((o) => o.id === orderId);
  const offer = useProductOffer(product.id, settledQty, clientId, draft?.deliveryDate);
  const add = useApiMutation(async (selectedId: string) => {
    const line = { productId: selectedId, unit: product.unit, qty, ...(selectedId === product.id ? {} : { substituteFor: product.id }) };
    return orderId ? api.orders.addLine(orderId, line) : api.orders.create({ clientId, source: "manual", lines: [line] });
  }, { success: (o) => `Ligne ajoutée au brouillon ${o.number}`, invalidate: [qk.orders.all, qk.dashboard], onSuccess: (o) => setSaved(o.id) });
  const current = qty > 0 && settledQty === qty && !offer.isFetching ? offer.data : undefined;
  return <SidePanel title="Ajouter au panier" subtitle={product.name} onClose={onClose}>
    {saved ? <div role="status" className="space-y-3"><p>La ligne est enregistrée dans le brouillon.</p>
      <Button variant="primary" onClick={() => navigate(`/orders/${saved}`)}>Voir mon panier</Button></div>
    : <div className="space-y-4">
      <Field label="Établissement"><Select aria-label="Établissement" value={clientId} onChange={(id) => { setClientId(id); setOrderId(""); }} placeholder="Choisir le client" options={(clients.data ?? []).map((c) => ({ value: c.id, label: c.name }))} /></Field>
      {clientId && <Field label="Panier"><Select aria-label="Panier" value={orderId} onChange={setOrderId} options={[{ value: "", label: "Nouveau brouillon" }, ...clientDrafts.map((o) => ({ value: o.id, label: o.number }))]} /></Field>}
      <Field label="Quantité"><Input aria-label="Quantité à commander" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
      {current ? <div aria-live="polite" className="space-y-2">
        <p><Qty value={current.deliverable} unit={product.unit} /> livrables le <DateLabel date={current.deliveryDate} /> · <Money value={current.quotedPrice} /> HT par unité{clientId ? "" : " (catalogue)"}</p>
        {current.deliverable >= qty ? <Button variant="primary" disabled={!clientId} loading={add.isPending} onClick={() => add.mutate(product.id)}>Ajouter au brouillon</Button> :
          <><p className="text-warning">Quantité indisponible pour cette livraison.</p>
            {current.requiresCallback ? <p>Le client demande un appel avant tout remplacement.</p> : !current.alternatives.length ? <p>Aucun remplacement livrable pour cette quantité.</p> : current.alternatives.map((p) => <div key={p.id} className="space-y-1 border-t border-border py-2">
              <strong>{p.name}</strong><p>{p.reason} · <Qty value={p.deliverable} unit={p.unit} /> · <Money value={p.quotedPrice} /> HT par unité</p>
              <Button disabled={!clientId} loading={add.isPending} onClick={() => add.mutate(p.id)}>Accepter ce remplacement</Button>
            </div>)}</>}
      </div> : <p role="status">{qty <= 0 || !Number.isFinite(qty) ? "Saisissez une quantité positive." : offer.isError ? "Disponibilité inconnue. Réessayez avant de commander." : "Vérification de la disponibilité…"}</p>}
    </div>}
  </SidePanel>;
}
