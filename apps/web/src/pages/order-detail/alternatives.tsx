import { useState } from "react";
import type { OrderDetail } from "@kit/shared";
import { api } from "@/lib/api";
import { qk, useApiMutation, useProductOffer } from "@/lib/queries";
import { useDocWrite } from "@/features/document/model";
import { Button, DateLabel, Money, Qty, SidePanel, Skeleton } from "@/ui";

export function AlternativesPanel({ order, line, onClose }: { order: OrderDetail; line: OrderDetail["lines"][number]; onClose: () => void }) {
  const { data, isLoading, isError, refetch } = useProductOffer(line.productId, line.qty, order.clientId, order.deliveryDate);
  const [choice, setChoice] = useState("");
  const [queued, setQueued] = useState(false);
  const [requestId] = useState(() => crypto.randomUUID());
  const callback = useApiMutation(() => api.calls.record({ turnId: requestId, sessionId: order.id, transcript: order.client.name, reply: "",
    reason: `Appeler au sujet de ${line.productName} · ${order.number}`, checks: [order.id], timings: {} }), {
    success: "Rappel enregistré pour l’équipe", invalidate: [["calls"]], onSuccess: () => setQueued(true) });
  const swap = useDocWrite("sale", order.id, (productId: string) => api.orders.updateLine(order.id, line.id,
    { productId, substituteFor: line.substituteFor ?? line.productId }), "Remplacement accepté");
  return <SidePanel title="Alternatives" subtitle={<>{line.productName} · <Qty value={line.qty} unit={line.unit} /> · <DateLabel date={order.deliveryDate} /></>} onClose={onClose}>
    {isLoading ? <Skeleton className="h-12" /> : isError || !data ? <Button onClick={() => refetch()}>Vérification impossible · Réessayer</Button> :
      <div className="space-y-4">
        {data.requiresCallback ? <p>Ce client demande un appel avant toute modification.</p>
          : !data.alternatives.length ? <p>Aucun produit comparable ne couvre cette quantité à la date de livraison.</p> :
          data.alternatives.map((p) => <div key={p.id} className="space-y-2 border-b border-border pb-3">
            <strong>{p.name}</strong><p>{p.reason} · <Qty value={p.deliverable} unit={p.unit} /> livrables.</p>
            <p><Money value={p.quotedPrice} /> HT par unité, contre <Money value={line.unitPrice} /> pour la ligne actuelle.</p>
            {order.status === "draft" && (choice === p.id ? <Button variant="primary" loading={swap.isPending} onClick={() => swap.mutate(p.id, { onSuccess: onClose })}>Confirmer le remplacement</Button>
              : <Button onClick={() => setChoice(p.id)}>Choisir ce produit</Button>)}
          </div>)}
        <Button disabled={queued} loading={callback.isPending} onClick={() => callback.mutate(undefined)}>{queued ? "Rappel enregistré" : "Demander un rappel"}</Button>
      </div>}
  </SidePanel>;
}
