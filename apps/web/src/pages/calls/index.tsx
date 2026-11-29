import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PhoneCall } from "lucide-react";
import { api } from "@/lib/api";
import { useApiMutation } from "@/lib/queries";
import { Button, DateLabel, EmptyState, Page, PageBody, PageHeader, Section, Tabs } from "@/ui";

export default function CallsPage() {
  const [view, setView] = useState("pending");
  const { data, isLoading, isError, refetch } = useQuery({ queryKey: ["calls", view], queryFn: () => api.calls.list(view === "pending") });
  const resolve = useApiMutation(api.calls.resolve, { success: "Rappel traité", invalidate: [["calls"]] });
  return <Page><PageHeader title="Rappels" tabs={<Tabs value={view} onChange={setView} items={[
    { id: "pending", label: "À traiter" }, { id: "all", label: "Journal des appels" }]} />}
    actions={<Button onClick={() => refetch()}>Actualiser</Button>} />
    <PageBody>{isError ? <EmptyState title="Journal indisponible" description="Réessayez pour consulter les demandes." icon={PhoneCall} /> :
      isLoading ? <p>Chargement…</p> : !data?.length ? <EmptyState icon={PhoneCall} title={view === "pending" ? "Aucun rappel en attente" : "Aucun appel enregistré"} /> :
        data.map((t) => <Section key={t.id} title={t.reason || "Conversation"} actions={<DateLabel date={t.at} format="datetime" />}>
          <div className="space-y-2 break-words p-3">
            {t.transcript && <p><strong>Client</strong> · {t.transcript}</p>}
            {t.reply && <p><strong>Réponse</strong> · {t.reply}</p>}
            {t.checks.map((line, i) => <p key={i} className="text-muted-foreground">{line}</p>)}
            {t.reason && !t.resolved && <Button size="sm" loading={resolve.isPending && resolve.variables === t.id} onClick={() => resolve.mutate(t.id)}>Marquer traité</Button>}
            {t.resolved && <span>Traité</span>}
          </div>
        </Section>)}</PageBody></Page>;
}
